from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from unittest.mock import patch

import pytest

from agent.clients import GeminiModelClient, ModelClientError, OpenAIClient
from agent.factory import create_model_client
from agent.parsing import parse_resolution
from agent.settings import DEFAULT_GEMINI_MODEL, get_settings
from api.dependencies import get_repository
from game.service import GameGenerationError, GameService, GameStateError


@pytest.mark.parametrize(
    "reply",
    [
        '{"outcome": "Done"}',
        '{"success": "false", "outcome": "Done"}',
        '{"success": 1, "outcome": "Done"}',
        "Maybe you escaped.",
        "A true friend comes to help.",
        "[]",
    ],
)
def test_ambiguous_resolution_rejected(reply):
    with pytest.raises(ValueError):
        parse_resolution(reply)


@pytest.mark.parametrize(
    "reply, expected", [("Success: You escape.", True), ("Failure: The door holds.", False)]
)
def test_explicit_plain_verdict(reply, expected):
    assert parse_resolution(reply)[0] is expected


def test_gemini_failure_is_an_exception():
    with patch("agent.clients.genai") as genai:
        genai.GenerativeModel.return_value.generate_content.side_effect = RuntimeError("offline")
        with pytest.raises(ModelClientError, match="offline"):
            GeminiModelClient("synthetic-key").get_response("hello")


def test_provider_selection(monkeypatch):
    monkeypatch.setattr("agent.settings._load_dotenv", lambda _: None)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "synthetic-key")
    monkeypatch.setenv("GEMINI_MODEL", "custom-model")
    get_settings.cache_clear()
    try:
        with patch("agent.factory.GeminiModelClient") as gemini:
            create_model_client()
            gemini.assert_called_once_with("synthetic-key", model_name="custom-model")
        monkeypatch.setenv("OPENAI_API_KEY", "synthetic-openai")
        get_settings.cache_clear()
        with patch("agent.factory.OpenAIClient") as openai:
            create_model_client()
            openai.assert_called_once()
    finally:
        get_settings.cache_clear()
    assert DEFAULT_GEMINI_MODEL != "gemini-1.5-flash"


def test_repository_is_shared():
    with ThreadPoolExecutor(max_workers=8) as pool:
        repositories = list(pool.map(lambda _: get_repository(), range(32)))
    assert all(repository is get_repository() for repository in repositories)


@pytest.mark.parametrize("operation", ["reroll_scenarios", "reroll_characters", "make_choice"])
def test_overlapping_mutation_is_rejected_and_failure_allows_retry(game_service, operation):
    game = game_service.create_game("fantasy", "Mira")
    if operation != "reroll_scenarios":
        game_service.select_scenario(
            game.game_id, 0, game_service.snapshot(game)["scenarioOptionSetId"]
        )
    if operation == "make_choice":
        game_service.select_character(
            game.game_id, 0, game_service.snapshot(game)["characterOptionSetId"]
        )
    # A second request has its own service, but shares the process repository.
    other = GameService(game_service.repository, game_service.dungeon_master)
    entered, release = Event(), Event()
    original = game_service.dungeon_master.model.get_response

    def fail_model(prompt):
        entered.set()
        assert release.wait(5)
        raise ModelClientError("offline")

    args = (game.game_id, "Cross carefully") if operation == "make_choice" else (game.game_id,)
    with patch.object(game_service.dungeon_master.model, "get_response", side_effect=fail_model):
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(getattr(game_service, operation), *args)
            try:
                assert entered.wait(5)
                with pytest.raises(GameStateError, match="in progress"):
                    getattr(other, operation)(*args)
            finally:
                release.set()
            with pytest.raises(GameGenerationError):
                first.result(timeout=5)
    assert game.current_rerolls == 0
    if game.current_event:
        assert game.current_event.event_outcome is None
        assert game.event_history == []
    getattr(game_service, operation)(*args)
    assert game_service.dungeon_master.model.get_response == original


def test_invalid_resolution_does_not_mutate_event(game_service):
    game = game_service.create_game("fantasy", "Mira")
    game_service.select_scenario(
        game.game_id, 0, game_service.snapshot(game)["scenarioOptionSetId"]
    )
    game_service.select_character(
        game.game_id, 0, game_service.snapshot(game)["characterOptionSetId"]
    )
    with patch.object(game_service.dungeon_master.model, "get_response", return_value="Maybe."):
        with pytest.raises(GameGenerationError):
            game_service.make_choice(game.game_id, "Run")
    assert game.current_event.player_input is None
    assert game.current_event.event_outcome is None
    assert game.event_history == []


def test_redirect_is_not_followed():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append(self.path)
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/leak")
            self.end_headers()

        def do_GET(self):
            requests.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        with pytest.raises(ModelClientError, match="status 302"):
            OpenAIClient(
                "synthetic-key", base_url=f"http://127.0.0.1:{server.server_port}"
            ).get_response("hi")
        assert requests == ["/chat/completions"]
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_failed_epilogue_leaves_adventure_retryable(game_service):
    game = game_service.create_game("fantasy", "Mira")
    game_service.select_scenario(
        game.game_id, 0, game_service.snapshot(game)["scenarioOptionSetId"]
    )
    game_service.select_character(
        game.game_id, 0, game_service.snapshot(game)["characterOptionSetId"]
    )
    game_service.make_choice(game.game_id, "Cross")
    game.current_floor = game.max_floors
    with patch.object(
        game_service.dungeon_master.model, "get_response", side_effect=ModelClientError("offline")
    ):
        with pytest.raises(GameGenerationError):
            game_service.next_floor(game.game_id)
    assert game.is_game_complete is False
    assert game.epilogue is None
    assert game.current_event is not None
    game_service.next_floor(game.game_id)
    assert game.is_game_complete is True


@pytest.mark.parametrize(
    "narrative", ['[door opens]', '{"success": false}', '[{"success": false}]']
)
def test_plain_verdict_precedes_narrative_json(narrative):
    reply = f"Success: You escape. {narrative}"
    assert parse_resolution(reply) == (True, reply)


@pytest.mark.parametrize(
    "reply",
    [
        '{"success": false, "nested": {"success": true, "outcome": "Done"}',
        '{"nested": {"success": true, "outcome": "Done"}}',
        '[{"success": true, "outcome": "Done"}]',
        '{"success": true, "outcome": "Done"} trailing',
        'null',
        '{"success": false, "outcome": "Done",}',
    ],
)
def test_resolution_requires_complete_top_level_object(reply):
    for response in (reply, f"```json\n{reply}\n```"):
        with pytest.raises(ValueError):
            parse_resolution(response)


def test_fenced_resolution_preserves_top_level_verdict():
    assert parse_resolution(
        '```json\n{"success": false, "outcome": "No", "nested": {"success": true}}\n```'
    ) == (False, "No")


def test_http_error_closes_without_reading_body():
    from io import BytesIO
    from unittest.mock import Mock
    from urllib.error import HTTPError

    body = Mock(wraps=BytesIO())
    body.read.side_effect = TimeoutError("body stalled")
    error = HTTPError("https://example.invalid", 503, "Unavailable", {}, body)
    with patch("agent.clients.build_opener") as opener:
        opener.return_value.open.side_effect = error
        with pytest.raises(ModelClientError, match="status 503"):
            OpenAIClient("synthetic-key").get_response("hi")
    body.read.assert_not_called()
    body.close.assert_called_once()


@pytest.mark.parametrize("kind", ["scenario", "character"])
def test_stale_selection_rejected_after_reroll(game_service, kind):
    game = game_service.create_game("fantasy", "Mira")
    if kind == "character":
        game_service.select_scenario(
            game.game_id, 0, game_service.snapshot(game)["scenarioOptionSetId"]
        )
    key = f"{kind}OptionSetId"
    displayed = game_service.snapshot(game)[key]
    getattr(game_service, f"reroll_{kind}s")(game.game_id)
    current = game_service.snapshot(game)
    with pytest.raises(GameStateError, match="options have changed"):
        getattr(game_service, f"select_{kind}")(game.game_id, 0, displayed)
    assert game_service.snapshot(game) == current
    getattr(game_service, f"select_{kind}")(game.game_id, 0, current[key])


def test_http_cleanup_error_preserves_status():
    from unittest.mock import Mock
    from urllib.error import HTTPError

    body = Mock()
    body.close.side_effect = OSError("close failed")
    error = HTTPError("https://example.invalid", 503, "Unavailable", {}, body)
    with patch("agent.clients.build_opener") as opener:
        opener.return_value.open.side_effect = error
        with pytest.raises(ModelClientError, match="status 503") as raised:
            OpenAIClient("synthetic-key").get_response("hi")
    assert raised.value.__cause__ is error
    body.read.assert_not_called()
    body.close.assert_called_once()


@pytest.mark.parametrize("verdicts", ["false, true", "true, false", "true, true"])
def test_duplicate_verdict_leaves_encounter_retryable(game_service, verdicts):
    game = game_service.create_game("fantasy", "Mira")
    game_service.select_scenario(
        game.game_id, 0, game_service.snapshot(game)["scenarioOptionSetId"]
    )
    game_service.select_character(
        game.game_id, 0, game_service.snapshot(game)["characterOptionSetId"]
    )
    first, second = verdicts.split(", ")
    reply = f'{{"success": {first}, "success": {second}, "outcome": "Done"}}'
    for response in (reply, f"```json\n{reply}\n```"):
        with patch.object(game_service.dungeon_master.model, "get_response", return_value=response):
            with pytest.raises(GameGenerationError, match="duplicate success"):
                game_service.make_choice(game.game_id, "Run")
        assert game.current_event.event_outcome is None
        assert game.current_event.player_input is None
        assert game.event_history == []
    game_service.make_choice(game.game_id, "Run")
    assert len(game.event_history) == 1


@pytest.mark.parametrize(
    "fields, expected",
    [
        ({"outcome": "  ", "description": " Opens. ", "narrative": "Later"}, "Opens."),
        ({"outcome": 42, "description": "\t", "narrative": " Escaped. "}, "Escaped."),
        ({"outcome": " First. ", "description": "Second"}, "First."),
    ],
)
def test_resolution_uses_first_nonblank_string(fields, expected):
    import json

    assert parse_resolution(json.dumps({"success": True, **fields})) == (True, expected)


def test_nested_duplicate_verdict_does_not_override_top_level():
    assert parse_resolution(
        '{"success": false, "outcome": "No", "nested": {"success": false, "success": true}}'
    ) == (False, "No")


def test_snapshot_pairs_option_ids_with_captured_descriptions(game_service):
    from game.core import Character, Scenario
    from game.service import _option_set_id

    game = game_service.create_game("fantasy", "Mira")
    game.character_options = [Character(character_description="Original hero")]
    scenarios, characters = game.scenario_options, game.character_options
    expected_scenarios = _option_set_id(scenarios)
    expected_characters = _option_set_id(characters)

    def replace_lists(options):
        # Deterministically interleave replacement between hashing and rendering.
        game.scenario_options = [Scenario(scenario_description="Replacement scenario")]
        game.character_options = [Character(character_description="Replacement hero")]
        return _option_set_id(options)

    with patch("game.service._option_set_id", side_effect=replace_lists):
        snapshot = game_service.snapshot(game)
    assert snapshot["scenarioOptionSetId"] == expected_scenarios
    assert snapshot["characterOptionSetId"] == expected_characters
    assert snapshot["scenarios"] == [option.scenario_description for option in scenarios]
    assert snapshot["characters"] == [option.character_description for option in characters]


@pytest.mark.parametrize("fail", [False, True])
def test_recovery_read_waits_for_choice_to_finish(game_service, fail):
    game = game_service.create_game("fantasy", "Mira")
    game_service.select_scenario(
        game.game_id, 0, game_service.snapshot(game)["scenarioOptionSetId"]
    )
    game_service.select_character(
        game.game_id, 0, game_service.snapshot(game)["characterOptionSetId"]
    )
    entered, release, read_started = Event(), Event(), Event()
    original = game_service.dungeon_master.model.get_response

    def delayed(prompt):
        entered.set()
        assert release.wait(5)
        if fail:
            raise ModelClientError("offline")
        return original(prompt)

    def read():
        read_started.set()
        return game_service.snapshot(game_service.get_game(game.game_id))

    with patch.object(game_service.dungeon_master.model, "get_response", side_effect=delayed):
        with ThreadPoolExecutor(max_workers=2) as pool:
            choice = pool.submit(game_service.make_choice, game.game_id, "Cross carefully")
            try:
                assert entered.wait(5)
                recovery = pool.submit(read)
                assert read_started.wait(5)
                from concurrent.futures import TimeoutError

                with pytest.raises(TimeoutError):
                    recovery.result(timeout=0.05)
            finally:
                release.set()
            if fail:
                with pytest.raises(GameGenerationError):
                    choice.result(timeout=5)
            else:
                choice.result(timeout=5)
            snapshot = recovery.result(timeout=5)
    assert snapshot["encounterResolved"] is not fail
    assert bool(snapshot["lastOutcome"]) is not fail


@pytest.mark.parametrize("via_response", [False, True])
def test_snapshot_waits_for_rollback_after_operation_returns(game_service, via_response):
    from threading import Lock

    from api.routes import _respond

    game = game_service.create_game("fantasy", "Mira")
    expected = game_service.snapshot(game)
    attempting_read = Event()

    class ObservedLock:
        def __init__(self):
            self.lock = Lock()

        def __enter__(self):
            attempting_read.set()
            self.lock.acquire()

        def __exit__(self, *args):
            self.lock.release()

    lock = ObservedLock()
    game.mutation_lock = lock
    # The operation has already returned its shared Game. Pause rollback at
    # its empty-dictionary window while a response tries to read that Game.
    previous = vars(game).copy()
    lock.lock.acquire()
    vars(game).clear()
    game.mutation_lock = lock
    with ThreadPoolExecutor(max_workers=1) as pool:
        reader = pool.submit(
            lambda: _respond(game_service, lambda: game)
            if via_response else game_service.snapshot(game)
        )
        try:
            assert attempting_read.wait(5)
            assert not reader.done()
        finally:
            vars(game).update(previous)
            lock.lock.release()
        result = reader.result(timeout=5)
    if via_response:
        assert result.uuid == expected["uuid"]
        assert result.current_rerolls == expected["currentRerolls"]
    else:
        assert result == expected


def test_snapshot_options_are_detached(game_service):
    from game.core import Event as GameEvent

    game = game_service.create_game("fantasy", "Mira")
    game.current_event = GameEvent()
    game.current_event.options = ["Cross carefully"]
    snapshot = game_service.snapshot(game)
    with game.mutation_lock:
        game.current_event.options.append("Turn back")
    assert snapshot["options"] == ["Cross carefully"]
