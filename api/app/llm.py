import os
import time
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv(override=True)


def ask_llm(prompt: str, output_model):
    """
    Gemini에 프롬프트를 전달하고
    지정된 Pydantic 모델 형태로 응답받습니다.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    primary_model = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
    fallback_models = [primary_model, "gemini-3.8-flash"]

    if not api_key:
        raise ValueError("GEMINI_API_KEY가 설정되지 않았습니다.")

    last_error = None

    for model_name in dict.fromkeys(fallback_models):
        try:
            llm = ChatGoogleGenerativeAI(
                model=model_name,
                google_api_key=api_key,
                temperature=0,
                max_output_tokens=8192,
                timeout=30,
                max_retries=0,
            )

            structured_llm = llm.with_structured_output(output_model)
            return structured_llm.invoke(prompt)

        except Exception as e:
            last_error = e
            error_msg = str(e)
            if "API_KEY" not in error_msg and "API key" not in error_msg:
                time.sleep(1)
                continue
            raise

    raise last_error