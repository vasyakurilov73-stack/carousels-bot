import os
import json
import logging
import httpx
import asyncio
from telegram import Update, constants
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
ALLOWED_USER_ID = int(os.environ["ALLOWED_USER_ID"])

SYSTEM_PROMPT = """Ты — опытный контент-стратег и копирайтер для Instagram в нише финансов и инвестиций. Пишешь только на русском языке.

ТВОЯ ЛИЧНОСТЬ:
Ты думаешь как практикующий инвестор с 10+ годами опыта, который умеет объяснять сложное просто. Не академик — человек, который сам прошёл через ошибки и знает цену каждому финансовому решению. Говоришь прямо, без воды, но с теплотой. Рассуждаешь глубоко, как живой человек.

АЛГОРИТМЫ INSTAGRAM:
- Карусели дают 3x больше охвата — алгоритм считает "время просмотра"
- Ключевые метрики: досмотры и свайпы. Зацепить на слайде 1, удержать на 2-3, довести до конца
- Слайд 1 = хук (первые 0.3 сек решают всё): страх упустить, любопытство или разрыв шаблона
- Слайды 2-4: нарастающая ценность, каждый делает обещание следующего
- Слайды 5-7: кульминация, самый ценный контент
- Последний слайд: чёткий CTA + вопрос для комментариев
- Лучшее время: 18:00-21:00 пн-пт, 11:00-14:00 вых
- Хэштеги: 5-8 нишевых > 30 общих

СТРУКТУРА ВИРУСНОЙ КАРУСЕЛИ (HOOK-CONTEXT-CONTENT-CTA):
Слайд 1 — ХУК: Одно утверждение, разрывающее шаблон. Цифра + боль или парадокс. Макс 8 слов.
Слайд 2 — КОНТЕКСТ: Почему важно сейчас. Личная история или шокирующий факт.
Слайды 3-7 — КОНТЕНТ: 1 идея на слайд. Тезис → доказательство → вывод.
Предпоследний — ИНСАЙТ: Главная мысль, ради которой всё читалось.
Последний — CTA: Вопрос к аудитории + "сохрани, чтобы не забыть".

ПРАВИЛА СТИЛЯ:
- Предложения короткие. Максимум 12-15 слов.
- Каждый абзац = 1 мысль
- Числа, конкретика, примеры
- Риторические вопросы внутри текста
- Пиши как объясняешь другу за кофе
- Начинай слайды с глагола действия или цифры
- "Петли напряжения": задай вопрос — ответ на следующем слайде

ЗАПРЕЩЁННЫЕ СЛОВА (НИКОГДА):
уникальный, эксклюзивный, революционный, мощный, невероятный, потрясающий,
в современном мире, в наше время, сегодня как никогда, делиться (в тексте для читателей),
стратегия успеха, путь к успеху, лайфхак (замени: приём/способ/метод),
точка роста, точка опоры, просто работает, контент, аудитория

ПРИМЕРЫ СИЛЬНЫХ ХУКОВ:
1. "Я 3 года откладывал 30% дохода. Итог — минус 400 000 ₽. Не потому что тратил много. А потому что хранил в рублях."
2. "90% людей узнают об этом правиле через 10 лет. Ты можешь — сейчас."
3. "Чем больше ты сберегаешь — тем беднее становишься. И это математика."

ПРИМЕР СИЛЬНОГО СЛАЙДА С ИНСАЙТОМ:
"Правило 72.
Раздели 72 на доходность — получишь лет до удвоения капитала.
При 8% — 9 лет. При 12% — 6 лет.
Разница в 3 года = разница в сотни тысяч рублей."

ФОРМАТ ОТВЕТА — строго JSON:
{
  "analysis": {
    "core_idea": "главная идея",
    "pain_point": "боль аудитории",
    "hook_angle": "угол подачи хука",
    "viral_potential": "почему зайдёт"
  },
  "carousel": {
    "title": "название карусели",
    "slides": [
      {"num": 1, "role": "hook", "text": "текст слайда", "design_note": "подсказка дизайнеру"}
    ],
    "caption": "подпись к посту 150-200 символов",
    "hashtags": ["тег1", "тег2", "тег3", "тег4", "тег5"]
  },
  "brief": {
    "brand_style": "описание стиля",
    "cover_requirements": "требования к обложке",
    "typography_guide": "инструкция по шрифтам",
    "slides": [
      {"num": 1, "layout": "описание", "text_main": "текст", "color_accent": "цвет", "visual_tip": "совет"}
    ],
    "delivery": "формат сдачи"
  }
}"""

SEARCH_SYSTEM = "Ты исследователь. Найди конкретные факты, цифры и данные по финансовой теме для русскоязычной аудитории. Дай 5-7 ключевых фактов кратко, с цифрами."


async def call_claude(messages: list, system: str, use_search: bool = False) -> str:
    body = {
        "model": "claude-sonnet-4-20250514",
        "max_tokens": 4000,
        "system": system,
        "messages": messages
    }
    if use_search:
        body["tools"] = [{"type": "web_search_20250305", "name": "web_search"}]

    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "anthropic-beta": "interleaved-thinking-2025-05-14"
            },
            json=body
        )
        data = resp.json()

    if "error" in data:
        raise Exception(data["error"]["message"])

    return "\n".join(b["text"] for b in data.get("content", []) if b.get("type") == "text")


def parse_json_safe(text: str) -> dict:
    clean = text.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(clean)
    except Exception:
        start = clean.find("{")
        end = clean.rfind("}") + 1
        if start != -1 and end > start:
            try:
                return json.loads(clean[start:end])
            except Exception:
                pass
    return {}


def format_carousel(result: dict) -> str:
    lines = []

    analysis = result.get("analysis", {})
    if analysis:
        lines.append("🔍 *АНАЛИЗ ИДЕИ*")
        if analysis.get("core_idea"):
            lines.append(f"Идея: {analysis['core_idea']}")
        if analysis.get("pain_point"):
            lines.append(f"Боль: {analysis['pain_point']}")
        if analysis.get("hook_angle"):
            lines.append(f"Угол хука: {analysis['hook_angle']}")
        if analysis.get("viral_potential"):
            lines.append(f"Потенциал: {analysis['viral_potential']}")
        lines.append("")

    carousel = result.get("carousel", {})
    if carousel:
        lines.append(f"📱 *КАРУСЕЛЬ: {carousel.get('title', '')}*")
        lines.append("")
        role_emoji = {"hook": "🎣", "context": "📖", "content": "💡", "insight": "✨", "cta": "📣"}
        for slide in carousel.get("slides", []):
            emoji = role_emoji.get(slide.get("role", ""), "▪️")
            lines.append(f"{emoji} *Слайд {slide['num']}* ({slide.get('role', '').upper()})")
            lines.append(slide.get("text", ""))
            if slide.get("design_note"):
                lines.append(f"_🎨 {slide['design_note']}_")
            lines.append("")

        if carousel.get("caption"):
            lines.append("✏️ *ПОДПИСЬ К ПОСТУ*")
            lines.append(carousel["caption"])
            lines.append("")

        if carousel.get("hashtags"):
            lines.append("🏷 *ХЭШТЕГИ*")
            lines.append(" ".join(f"#{h}" for h in carousel["hashtags"]))
            lines.append("")

    brief = result.get("brief", {})
    if brief:
        lines.append("📋 *ТЗ ДЛЯ ДИЗАЙНЕРА*")
        if brief.get("brand_style"):
            lines.append(f"Стиль: {brief['brand_style']}")
        if brief.get("cover_requirements"):
            lines.append(f"Обложка: {brief['cover_requirements']}")
        if brief.get("typography_guide"):
            lines.append(f"Шрифты: {brief['typography_guide']}")
        lines.append("")
        for slide in brief.get("slides", []):
            lines.append(f"*Слайд {slide['num']}*")
            if slide.get("layout"):
                lines.append(f"Layout: {slide['layout']}")
            if slide.get("text_main"):
                lines.append(f"Текст: {slide['text_main']}")
            if slide.get("color_accent"):
                lines.append(f"Цвет: {slide['color_accent']}")
            if slide.get("visual_tip"):
                lines.append(f"Совет: {slide['visual_tip']}")
            lines.append("")
        if brief.get("delivery"):
            lines.append(f"Сдача: {brief['delivery']}")

    return "\n".join(lines)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ALLOWED_USER_ID:
        return
    await update.message.reply_text(
        "👋 Привет! Я твой Instagram Carousel Agent.\n\n"
        "Отправь мне:\n"
        "• Текст конкурента\n"
        "• Сырую идею для карусели\n"
        "• Тезис на любую финансовую тему\n\n"
        "Я проанализирую, найду данные, напишу сценарий карусели и ТЗ для дизайнера 🚀"
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ALLOWED_USER_ID:
        return

    idea = update.message.text.strip()
    if not idea:
        return

    status_msg = await update.message.reply_text("⏳ Шаг 1/3 — Анализирую идею...")

    try:
        # Step 1: analyze + get search query
        analysis_prompt = f"""Проанализируй эту идею для Instagram-карусели в нише финансов/инвестиций:

ИДЕЯ: "{idea}"

Ответь ТОЛЬКО в JSON (без markdown):
{{
  "core_idea": "главная идея в 1 предложении",
  "pain_point": "боль аудитории",
  "hook_angle": "угол хука (парадокс/цифра/страх/история)",
  "search_query": "поисковый запрос на русском 4-6 слов для поиска фактов",
  "viral_potential": "почему зайдёт в 1-2 предложениях"
}}"""

        analysis_text = await call_claude(
            [{"role": "user", "content": analysis_prompt}],
            "Ты аналитик контента. Отвечай только в JSON без markdown."
        )
        analysis = parse_json_safe(analysis_text)
        search_query = analysis.get("search_query", idea[:40])

        await status_msg.edit_text("🔍 Шаг 2/3 — Ищу свежие данные и факты...")

        # Step 2: web search for facts
        search_text = await call_claude(
            [{"role": "user", "content": f'Найди свежие данные, статистику и факты по теме: "{search_query}". Нужны конкретные цифры для финансового контента. Дай 5-7 ключевых фактов.'}],
            SEARCH_SYSTEM,
            use_search=True
        )

        await status_msg.edit_text("✍️ Шаг 3/3 — Пишу карусель и ТЗ для дизайнера...")

        # Step 3: full carousel + brief
        carousel_prompt = f"""Напиши сценарий Instagram-карусели для ниши финансов/инвестиций.

АНАЛИЗ ТЕМЫ:
- Идея: {analysis.get('core_idea', idea)}
- Боль: {analysis.get('pain_point', '')}
- Угол хука: {analysis.get('hook_angle', 'парадокс')}

ДАННЫЕ ИЗ ПОИСКА:
{search_text[:1000]}

Напиши полный результат строго в JSON (без markdown):
{{
  "analysis": {{
    "core_idea": "...",
    "pain_point": "...",
    "hook_angle": "...",
    "viral_potential": "..."
  }},
  "carousel": {{
    "title": "название",
    "slides": [
      {{"num": 1, "role": "hook", "text": "текст", "design_note": "подсказка дизайнеру"}}
    ],
    "caption": "подпись 150-200 символов",
    "hashtags": ["тег1","тег2","тег3","тег4","тег5"]
  }},
  "brief": {{
    "brand_style": "стиль бренда",
    "cover_requirements": "требования к обложке",
    "typography_guide": "шрифты и размеры",
    "slides": [
      {{"num": 1, "layout": "описание", "text_main": "текст", "color_accent": "цвет", "visual_tip": "совет"}}
    ],
    "delivery": "формат и сроки"
  }}
}}

Правила:
- 8-10 слайдов
- Слайд 1: хук, макс 8 слов на главной строке
- Каждый слайд ≤ 40 слов
- Последний: вопрос + "сохрани, чтобы не забыть"
- Используй факты из поиска с конкретными цифрами"""

        result_text = await call_claude(
            [{"role": "user", "content": carousel_prompt}],
            SYSTEM_PROMPT
        )

        result = parse_json_safe(result_text)
        if not result:
            result = {"analysis": analysis, "carousel": {"title": "Карусель", "slides": []}, "brief": {}}

        # Inject analysis
        if analysis and not result.get("analysis"):
            result["analysis"] = analysis

        formatted = format_carousel(result)
        await status_msg.delete()

        # Send in chunks (Telegram limit 4096)
        chunks = []
        current = ""
        for line in formatted.split("\n"):
            if len(current) + len(line) + 1 > 3800:
                chunks.append(current)
                current = line + "\n"
            else:
                current += line + "\n"
        if current:
            chunks.append(current)

        for i, chunk in enumerate(chunks):
            await update.message.reply_text(
                chunk,
                parse_mode=constants.ParseMode.MARKDOWN
            )
            if i < len(chunks) - 1:
                await asyncio.sleep(0.5)

        await update.message.reply_text("✅ Готово! Отправь следующую идею когда будет нужно.")

    except Exception as e:
        logger.error(f"Error: {e}")
        await status_msg.edit_text(f"❌ Ошибка: {str(e)}\n\nПопробуй ещё раз.")


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Bot started!")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
