import asyncio


async def main() -> None:
    from core.voice.text_to_speech import TextToSpeech

    tts = TextToSpeech()
    tts.set_voice("futuristic")
    await tts.speak("Text to speech test. If you can hear this, Jarvis voice is working.")


if __name__ == "__main__":
    asyncio.run(main())

