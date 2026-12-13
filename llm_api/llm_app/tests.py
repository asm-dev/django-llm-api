import json
from unittest.mock import MagicMock, patch

from django.test import TestCase
from django.urls import reverse

from .models import QAEntry


def fake_client(answer="Paris"):
    client = MagicMock()
    client.chat.completions.create.return_value.choices = [
        MagicMock(message=MagicMock(content=answer))
    ]
    return client


class GroqAPIViewTests(TestCase):
    def setUp(self):
        self.url = reverse("groq-api")

    def post(self, payload):
        body = payload if isinstance(payload, str) else json.dumps(payload)
        return self.client.post(self.url, data=body, content_type="application/json")

    @patch("llm_app.views.get_client")
    def test_returns_model_answer_and_stores_it(self, get_client):
        get_client.return_value = fake_client("Paris")

        response = self.post({"prompt": "Capital of France?"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"question": "Capital of France?", "response": "Paris"})
        self.assertEqual(QAEntry.objects.get().answer, "Paris")

    @patch("llm_app.views.get_client")
    def test_reuses_stored_answer_without_calling_the_model(self, get_client):
        QAEntry.objects.create(question="Capital of France?", answer="Paris")

        response = self.post({"prompt": "Capital of France?"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["response"], "Paris")
        self.assertEqual(response.json()["mode"], "Se han reutilizado datos")
        get_client.assert_not_called()

    @patch("llm_app.views.get_client")
    def test_uses_default_model_when_none_is_given(self, get_client):
        client = get_client.return_value = fake_client()

        self.post({"prompt": "Hi"})

        self.assertEqual(client.chat.completions.create.call_args.kwargs["model"], "llama3-8b-8192")

    @patch("llm_app.views.get_client")
    def test_uses_model_given_in_the_request(self, get_client):
        client = get_client.return_value = fake_client()

        self.post({"prompt": "Hi", "model": "other-model"})

        self.assertEqual(client.chat.completions.create.call_args.kwargs["model"], "other-model")

    def test_returns_400_when_prompt_is_missing(self):
        response = self.post({})

        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json())

    def test_returns_400_when_body_is_not_valid_json(self):
        response = self.post("not json")

        self.assertEqual(response.status_code, 400)

    def test_returns_400_when_body_is_not_an_object(self):
        response = self.post([1, 2])

        self.assertEqual(response.status_code, 400)

    @patch("llm_app.views.get_client")
    def test_returns_500_and_stores_nothing_when_the_model_fails(self, get_client):
        get_client.return_value.chat.completions.create.side_effect = RuntimeError("boom")

        response = self.post({"prompt": "Hi"})

        self.assertEqual(response.status_code, 500)
        self.assertFalse(QAEntry.objects.exists())

    def test_rejects_get_requests(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)


class QAEntryTests(TestCase):
    def test_str_returns_the_question(self):
        self.assertEqual(str(QAEntry(question="Why?", answer="Because")), "Why?")
