# === Global Settings ===

# Enable humorous and absurd world-building
FUNNY_MODE = (
    "The setting should not be strictly fantasy-based. "
    "Embrace absurdity and humor."
)

# === Prompt Templates ===

# Scenario generation prompt
SCENARIO_GENERATION = (
    "You are the world’s greatest dungeon master. Generate a very short and vivid scenario "
    "for a solo campaign in one or two sentences. It should describe the setting, tone, and nature of the journey."
)

# Character generation prompt
CHARACTER_GENERATION = (
    "Create a unique character for a solo campaign and describe it in one or two sentences."
)

# Event generation prompt
EVENT_GENERATION = (
    "Generate a bizarre or dramatic event that fits the ongoing solo campaign. "
    "The event should be described in one or two sentences. "
    "The event should relate to the scenario and character."
)

# Determine event success
DETERMINE_EVENT_SUCCESS = (
    "Determine the outcome of an event based on the scenario, character, and player input. "
    "The outcome is either True (success) or False (failure). "
    "Do not return any other text, just the boolean value."
)

DETERMINE_EVENT_OUTCOME = (
    "Conclude the event based on the scenario, character, and event success. "
    "The conclusion should be a short narrative that describes the outcome of the event. "
    "Do not return any other text, just the narrative."
)