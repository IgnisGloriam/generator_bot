from fastapi import FastAPI
from pydantic import BaseModel
from llama_cpp import Llama
import os

app = FastAPI()

# Инициализируем модель (загружается один раз при старте контейнера)
MODEL_PATH = "/app/models/qwen2-1.5b-instruct-q4_k_m.gguf"
llm = Llama(
    model_path=MODEL_PATH,
    n_ctx=2048, # Окно контекста
    n_threads=4 # Количество потоков процессора
)

class ChatRequest(BaseModel):
    messages: list # Список словарей [{"role": "...", "content": "..."}]
    temperature: float = 0.7

@app.post("/generate")
def generate_text(req: ChatRequest):
    # llama_cpp_python поддерживает формат сообщений OpenAI ChatML
    response = llm.create_chat_completion(
        messages=req.messages,
        temperature=req.temperature,
        max_tokens=512
    )
    return {"text": response["choices"][0]["message"]["content"]}