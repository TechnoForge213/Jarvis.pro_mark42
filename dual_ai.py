import asyncio
import logging
import os
import httpx
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GROQ_API_KEY   = os.getenv("GROQ_API_KEY")


class DualAI:
    """
    Queries Gemini and Groq (Llama 3) in parallel, then synthesizes
    the single best answer using Gemini as the judge.
    Both services are 100% free with no credit card required.
    """

    def __init__(self):
        self._available = bool(GEMINI_API_KEY and GROQ_API_KEY)
        if not self._available:
            logging.warning(
                "DualAI: GEMINI_API_KEY or GROQ_API_KEY missing in .env — dual AI disabled."
            )
        else:
            logging.info("DualAI: Gemini + Groq (Llama 3) ready.")

    @property
    def available(self) -> bool:
        return self._available

    async def _call_gemini(self, client: httpx.AsyncClient, prompt: str) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
        )
        response = await client.post(
            url,
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.7, "maxOutputTokens": 1024},
            },
            timeout=30,
        )
        response.raise_for_status()
        return response.json()["candidates"][0]["content"]["parts"][0]["text"]

    async def _call_groq(self, client: httpx.AsyncClient, prompt: str) -> str:
        response = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            json={
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.7,
                "max_tokens": 1024,
            },
            timeout=30,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]

    async def _best_of(
        self, client: httpx.AsyncClient, question: str, ans_a: str, ans_b: str
    ) -> str:
        prompt = (
            f"You are an expert judge. You have two AI responses to the same question.\n"
            f"Produce ONE single best answer using the most accurate and complete points from both.\n"
            f"Do NOT say you are combining anything. Just give the best direct answer.\n\n"
            f"QUESTION: {question}\n\n"
            f"RESPONSE A: {ans_a}\n\n"
            f"RESPONSE B: {ans_b}\n\n"
            f"Best answer:"
        )
        return await self._call_gemini(client, prompt)

    async def ask(self, question: str) -> str:
        """
        Ask both AIs in parallel, return a single best answer.
        Falls back gracefully if one API fails.
        Returns empty string if both fail.
        """
        if not self._available:
            return ""

        try:
            async with httpx.AsyncClient() as client:
                gemini_result, groq_result = await asyncio.gather(
                    self._call_gemini(client, question),
                    self._call_groq(client, question),
                    return_exceptions=True,
                )

                # Both failed
                if isinstance(gemini_result, Exception) and isinstance(groq_result, Exception):
                    logging.warning(f"DualAI: Both APIs failed. Gemini={gemini_result} Groq={groq_result}")
                    return ""

                # One failed — return the other directly
                if isinstance(gemini_result, Exception):
                    logging.warning(f"DualAI: Gemini failed, using Groq only. {gemini_result}")
                    return groq_result

                if isinstance(groq_result, Exception):
                    logging.warning(f"DualAI: Groq failed, using Gemini only. {groq_result}")
                    return gemini_result

                # Both succeeded — synthesize the best answer
                best = await self._best_of(client, question, gemini_result, groq_result)
                return best

        except Exception as e:
            logging.error(f"DualAI.ask() failed: {e}")
            return ""
