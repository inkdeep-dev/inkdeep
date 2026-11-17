from abc import ABC, abstractmethod
import google.generativeai as genai

class ModelClient(ABC):
    """
    Abstract base class to interface with LLM models.
    """

    @abstractmethod
    def get_response(self, prompt: str) -> str:
        """
        Method to get a response from the model based on the provided prompt.
        """
        pass


class GeminiModelClient(ModelClient):
    """
    Class object for the Gemini model client.
    """

    def __init__(self, api_key: str, model_name: str = "gemini-1.5-flash") -> None:
        """
        Initialize the Gemini model client.

        Args:
            api_key (str): Your Google API key for Gemini access.
            model_name (str): The name of the Gemini model to use.
        """
        self.api_key = api_key
        self.model_name = model_name
        genai.configure(api_key=self.api_key)
        self.model = genai.GenerativeModel(model_name=self.model_name)

    def get_response(self, prompt: str) -> str:
        """
        Get a response from the Gemini model.

        Args:
            prompt (str): The input prompt string.

        Returns:
            str: The model's response.
        """
        try:
            response = self.model.generate_content(prompt)
            return response.text
        except Exception as e:
            return f"[Error communicating with Gemini model: {e}]"
