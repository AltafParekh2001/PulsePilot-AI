import os

from huggingface_hub import InferenceClient, get_token

from automation import AutomationService


MODEL_NAME = "meta-llama/Llama-3.1-8B-Instruct"
MAX_HISTORY = 12
MAX_TOKENS = 800
TITLE_MAX_TOKENS = 24


class ChatbotService:
    def __init__(
        self,
        model_name=MODEL_NAME,
        max_history=MAX_HISTORY,
        max_tokens=MAX_TOKENS,
        title_max_tokens=TITLE_MAX_TOKENS,
    ):
        self.model_name = model_name
        self.max_history = max_history
        self.max_tokens = max_tokens
        self.title_max_tokens = title_max_tokens
        self.hf_token = (
            os.getenv("HF_TOKEN")
            or os.getenv("HUGGINGFACEHUB_API_TOKEN")
            or get_token()
        )
        self.client = InferenceClient(self.model_name, token=self.hf_token)
        self.automation = AutomationService()

    @property
    def token_ready(self):
        return bool(self.hf_token)

    def normalize_history(self, history):
        cleaned_history = []

        for item in history or []:
            if not isinstance(item, dict):
                continue

            role = item.get("role")
            content = str(item.get("content", "")).strip()
            if role in {"user", "assistant"} and content:
                cleaned_history.append({"role": role, "content": content})

        return cleaned_history[-self.max_history :]

    def build_messages(self, user_input, history=None):
        prompt = str(user_input or "").strip()
        if not prompt:
            raise ValueError("Please enter a message before sending.")

        messages = self.normalize_history(history)
        messages.append({"role": "user", "content": prompt})
        return messages[-self.max_history :]

    def get_response(self, user_input, history=None):
        messages = self.build_messages(user_input, history)

        automation_result = self.try_automation(user_input, messages)
        if automation_result is not None:
            return automation_result

        try:
            response = self.client.chat_completion(
                messages=messages,
                max_tokens=self.max_tokens,
                temperature=0.7,
            )
        except Exception as exc:
            raise RuntimeError(self.format_error(exc)) from exc

        reply = response.choices[0].message.content.strip()
        updated_history = messages + [{"role": "assistant", "content": reply}]
        finish_reason = getattr(response.choices[0], "finish_reason", None)
        title = self.generate_chat_title(updated_history)

        return {
            "reply": reply,
            "title": title,
            "history": updated_history[-self.max_history :],
            "finish_reason": finish_reason,
        }

    def stream_response(self, user_input, history=None):
        messages = self.build_messages(user_input, history)

        automation_result = self.try_automation(user_input, messages)
        if automation_result is not None:
            yield {"type": "done", **automation_result}
            return

        assembled_chunks = []
        finish_reason = None

        try:
            stream = self.client.chat_completion(
                messages=messages,
                max_tokens=self.max_tokens,
                temperature=0.7,
                stream=True,
            )
            for chunk in stream:
                delta = self.extract_stream_delta(chunk)
                if delta:
                    assembled_chunks.append(delta)
                    yield {"type": "chunk", "delta": delta}

                chunk_finish_reason = self.extract_finish_reason(chunk)
                if chunk_finish_reason:
                    finish_reason = chunk_finish_reason
        except Exception as exc:
            raise RuntimeError(self.format_error(exc)) from exc

        reply = "".join(assembled_chunks).strip()
        updated_history = messages + [{"role": "assistant", "content": reply}]
        title = self.generate_chat_title(updated_history)

        yield {
            "type": "done",
            "reply": reply,
            "title": title,
            "history": updated_history[-self.max_history :],
            "finish_reason": finish_reason,
        }

    def format_error(self, exc):
        message = str(exc)
        lowered = message.lower()

        if "api_key" in lowered:
            return (
                "Authentication error: add a Hugging Face token in HF_TOKEN "
                "or log in with `hf auth login`."
            )
        if "403" in message or "forbidden" in lowered:
            return (
                "Permission error: your Hugging Face token does not currently allow "
                "Inference Providers requests. Create a fine-grained token with that permission."
            )
        return f"API error: {message}"

    def try_automation(self, user_input, messages):
        try:
            automation_reply = self.automation.maybe_handle(user_input)
        except Exception as exc:
            raise RuntimeError(f"Automation error: {exc}") from exc

        if automation_reply is None:
            return None

        updated_history = messages + [{"role": "assistant", "content": automation_reply}]
        return {
            "reply": automation_reply,
            "title": self.generate_chat_title(updated_history),
            "history": updated_history[-self.max_history :],
            "finish_reason": "stop",
        }

    def generate_chat_title(self, history):
        normalized_history = self.normalize_history(history)
        if not normalized_history:
            return "New chat"

        if not self.token_ready:
            return self.fallback_chat_title(normalized_history)

        title_messages = [
            {
                "role": "system",
                "content": (
                    "You write short, polished titles for chat conversations. "
                    "Reply with only the title, no quotes or extra text. "
                    "Keep it between 2 and 5 words, clear, human, and specific. "
                    "Do not use vague labels like New Chat, Hi, Hello, or Conversation."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Create a meaningful title for this conversation.\n\n"
                    f"{self.format_history_for_title(normalized_history)}"
                ),
            },
        ]

        try:
            response = self.client.chat_completion(
                messages=title_messages,
                max_tokens=self.title_max_tokens,
                temperature=0.3,
            )
            title = response.choices[0].message.content.strip()
        except Exception:
            return self.fallback_chat_title(normalized_history)

        return self.clean_chat_title(title, normalized_history)

    def format_history_for_title(self, history):
        relevant_items = history[-6:]
        lines = []

        for item in relevant_items:
            role = item["role"].capitalize()
            content = " ".join(item["content"].split())
            if len(content) > 160:
                content = f"{content[:157].rstrip()}..."
            lines.append(f"{role}: {content}")

        return "\n".join(lines)

    def clean_chat_title(self, title, history):
        cleaned = " ".join(str(title or "").replace("\n", " ").split())
        cleaned = cleaned.strip(" \"'`|:.-")

        if not cleaned:
            return self.fallback_chat_title(history)

        if len(cleaned) > 48:
            cleaned = f"{cleaned[:45].rstrip(' ,;:-') }..."

        lowered = cleaned.lower()
        if lowered in {"hi", "hello", "hey", "new chat", "conversation", "chat"}:
            return self.fallback_chat_title(history)

        return cleaned

    def fallback_chat_title(self, history):
        first_user_message = next(
            (item["content"] for item in history if item["role"] == "user" and item["content"].strip()),
            "",
        )
        normalized = " ".join(first_user_message.split()).strip()
        lowered = normalized.lower()

        if not normalized:
            return "New chat"

        if lowered in {"hi", "hello", "hey", "yo", "sup", "hii", "ok", "okay"}:
            return "General Help"

        words = [word.strip(".,!?;:()[]{}\"'") for word in normalized.split()]
        words = [word for word in words if word]
        compact_title = " ".join(words[:5]).strip()

        if len(compact_title) < 4:
            return "Quick Question"

        if len(compact_title) > 36:
            compact_title = f"{compact_title[:33].rstrip(' ,;:-')}..."

        return compact_title.title()

    def extract_stream_delta(self, chunk):
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            return ""

        delta = getattr(choices[0], "delta", None)
        if delta is None:
            return ""

        content = getattr(delta, "content", None)
        if isinstance(content, str):
            return content

        if isinstance(content, list):
            parts = []
            for item in content:
                text = getattr(item, "text", None)
                if text:
                    parts.append(text)
            return "".join(parts)

        return ""

    def extract_finish_reason(self, chunk):
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            return None
        return getattr(choices[0], "finish_reason", None)
