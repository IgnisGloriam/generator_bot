import asyncio
import os
import aiohttp
import base64
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import BufferedInputFile
from sqlalchemy import select
from database import init_db, AsyncSessionLocal, User, Message

BOT_TOKEN = os.getenv("BOT_TOKEN")
LLM_URL = os.getenv("LLM_URL")
IMG_URL = os.getenv("IMG_URL")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Вспомогательная функция: получить или создать юзера
async def get_user(session, user_id):
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        user = User(id=user_id)
        session.add(user)
        await session.commit()
    return user

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    async with AsyncSessionLocal() as session:
        await get_user(session, message.from_user.id)
    await message.answer("Привет! Я бот с памятью. Пиши мне текст или генерируй картинки командой /img <описание>.")

@dp.message(Command("temp"))
async def cmd_temp(message: types.Message):
    try:
        new_temp = float(message.text.split()[1])
        if not (0.1 <= new_temp <= 2.0):
            raise ValueError
    except (IndexError, ValueError):
        await message.answer("Использование: /temp 0.7 (от 0.1 до 2.0)")
        return

    async with AsyncSessionLocal() as session:
        user = await get_user(session, message.from_user.id)
        user.temperature = new_temp
        await session.commit()
    await message.answer(f"Температура установлена на {new_temp}")

@dp.message(Command("remember"))
async def cmd_remember(message: types.Message):
    fact = message.text.replace("/remember", "").strip()
    if not fact:
        await message.answer("Что именно мне запомнить? Напиши: /remember Я люблю пиццу.")
        return
        
    async with AsyncSessionLocal() as session:
        user = await get_user(session, message.from_user.id)
        # Добавляем факт в долгосрочную память
        user.long_term_memory += f"\n- {fact}"
        await session.commit()
    await message.answer("Я это запомнил надолго!")

@dp.message(Command("img"))
async def cmd_img(message: types.Message):
    prompt = message.text.replace("/img", "").strip()
    if not prompt:
        await message.answer("Напиши промпт после команды /img")
        return
        
    msg = await message.answer("Генерирую изображение (это может занять время)...")
    
    async with aiohttp.ClientSession() as http_session:
        async with http_session.post(IMG_URL, json={"prompt": prompt}) as resp:
            data = await resp.json()
            
    img_bytes = base64.b64decode(data["image_base64"])
    photo = BufferedInputFile(img_bytes, filename="image.png")
    
    await msg.delete()
    await message.answer_photo(photo=photo, caption=prompt)

@dp.message()
async def chat_handler(message: types.Message):
    user_id = message.from_user.id
    user_text = message.text
    
    async with AsyncSessionLocal() as session:
        user = await get_user(session, user_id)
        
        # 1. Сохраняем сообщение юзера (Краткосрочная память)
        new_msg = Message(user_id=user_id, role="user", content=user_text)
        session.add(new_msg)
        await session.commit()
        
        # 2. Достаем последние 6 сообщений для контекста
        result = await session.execute(
            select(Message).where(Message.user_id == user_id).order_by(Message.created_at.desc()).limit(6)
        )
        history = result.scalars().all()[::-1] # Разворачиваем в хронологическом порядке
        
        # 3. Формируем System Prompt с интеграцией ДОЛГОСРОЧНОЙ памяти
        system_prompt = "Ты полезный ассистент."
        if user.long_term_memory:
            system_prompt += f" Важная информация о пользователе: {user.long_term_memory}"
            
        messages_payload = [{"role": "system", "content": system_prompt}]
        for h in history:
            messages_payload.append({"role": h.role, "content": h.content})

    # 4. Отправляем запрос в LLM микросервис
    await message.bot.send_chat_action(chat_id=user_id, action="typing")
    async with aiohttp.ClientSession() as http_session:
        async with http_session.post(LLM_URL, json={"messages": messages_payload, "temperature": user.temperature}) as resp:
            llm_data = await resp.json()
            bot_reply = llm_data["text"]

    # 5. Сохраняем ответ бота
    async with AsyncSessionLocal() as session:
        bot_msg = Message(user_id=user_id, role="assistant", content=bot_reply)
        session.add(bot_msg)
        await session.commit()

    await message.answer(bot_reply)

async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())