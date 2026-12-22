#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Собирает постоянные страницы товаров для витрины termoomsk-gif.github.io/ogon-truba-diler.

Вход:  products.json  (тот же файл, что отдаётся сайту как js/products-data.js)
Выход: tovar/<slug>.html  — по одной странице на товар (96 шт.)
       js/product-pages.js  — карта «название товара → относительная ссылка», её читает index.html

Зачем: на сайте товар открывается модальным окном, у которого нет своего адреса.
Постоянная страница даёт ссылку, которую можно отправить в чат (Авито, Telegram,
WhatsApp) с превью — фото, названием и ценой, а также попадание в поиск.

Запуск:  python3 _tools/собрать_страницы_товаров.py
Проверка: сначала сверяет products.json с js/products-data.js — если расходятся,
печатает предупреждение (сайт показывает данные из products-data.js).
"""
import datetime
import json
import re
import sys
from urllib.parse import quote
from pathlib import Path

КОРЕНЬ = Path(__file__).resolve().parent.parent
БАЗА_САЙТА = "https://termoomsk-gif.github.io/ogon-truba-diler"
ТЕЛЕФОН = "+7 928 457-73-59"
ПОЧТА = "termoomsk@mail.ru"

# ── подписи характеристик приводим к одному виду ────────────────────────────
# в products.json вес лежит под тремя разными ключами, габариты — под одним
ПОДПИСИ = {
    "Вес": "Вес",
    "Вес, кг": "Вес",
    "Масса, кг": "Вес",
    "ДxШxВ": "Габариты (Д×Ш×В)",
    "Д×Ш×В": "Габариты (Д×Ш×В)",
}

# ── SEO: что за изделие, своими словами — для УНИКАЛЬНЫХ description ─────────
# 22.12.2026: раньше <meta name="description"> брался из desc товара в products.json,
# а он у завода один и тот же («ООО «Огонь Труба» предлагает вам серию…»): на 96 карточек
# приходилось всего 17 уникальных описаний, одно повторялось 40 раз. Поисковик считает
# это дублями, поэтому description теперь собирается из модели, категории, мощности, цены
# и гарантии — он уникален для каждой карточки.
КАТ_ФРАЗЫ = {
    "Котлы": "водогрейный котёл",
    "Парогенераторы": "парогенератор",
    "Горелки": "горелка",
    "Воздухонагреватели": "воздухонагреватель",
}
КАТ_ПРОДАЖА = {
    "Котлы": "Отопление цеха, СТО, склада или ангара без газа и без дорогого топлива: "
             "котёл работает на отработанном масле, дизтопливе или печном топливе.",
    "Парогенераторы": "Пар для мойки, СТО, пищевого производства, прачечной или теплицы: "
                      "работает на отработанном масле и дизтопливе.",
    "Горелки": "Многотопливная горелка к котлу: регулировка мощности, стабильное горение "
               "на отработанном масле, дизтопливе и печном топливе.",
    "Воздухонагреватели": "Прямой обогрев цеха, ангара, малярки или склада без воды и "
                          "теплоносителя: работает на отработанном масле и дизтопливе.",
}
ГАРАНТИЯ = {"Котлы": "12 месяцев на теплообменник", "Парогенераторы": "12 месяцев на теплообменник",
            "Горелки": "8 месяцев (отопительный сезон)", "Воздухонагреватели": "12 месяцев на теплообменник"}

ПЕРЕВОД = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "c",
    "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
    "я": "ya",
}


def транслит(текст: str) -> str:
    низ = текст.lower()
    out = []
    for символ in низ:
        if символ in ПЕРЕВОД:
            out.append(ПЕРЕВОД[символ])
        elif символ.isalnum():
            out.append(символ)
        else:
            out.append("-")
    slug = re.sub(r"-+", "-", "".join(out)).strip("-")
    return slug or "tovar"


def esc(значение) -> str:
    return (
        str(значение)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def нормализовать(ключ: str, значение):
    """Одна подпись на характеристику + единицы измерения в значении."""
    подпись = ПОДПИСИ.get(ключ, ключ)
    if isinstance(значение, list):
        значение = ", ".join(str(з) for з in значение)
    текст = str(значение).replace("\u00a0", " ").strip()

    if подпись == "Вес":
        текст = re.sub(r"\s*кг\.?$", "", текст)
        return подпись, текст + " кг"
    if подпись.startswith("Габариты"):
        текст = re.sub(r"\s*мм\.?$", "", текст)
        текст = текст.replace("x", "×").replace("X", "×").replace("*", "×")
        return подпись, текст + " мм"
    return подпись, текст


def характеристики(товар):
    строки = []
    for ключ, значение in (товар.get("specs") or {}).items():
        if ключ == "Доп.":
            continue
        подпись, текст = нормализовать(ключ, значение)
        строки.append((подпись, текст))
    return строки


def цена_текст(цена):
    if цена in (None, "", "по запросу"):
        return "Цена по запросу", None
    try:
        число = int(float(цена))
    except (TypeError, ValueError):
        return str(цена), None
    return f"{число:,}".replace(",", " ") + " ₽", число


def обрезать(текст: str, длина: int = 190) -> str:
    текст = re.sub(r"\s+", " ", (текст or "")).strip()
    if len(текст) <= длина:
        return текст
    кусок = текст[:длина]
    точка = кусок.rfind(". ")
    if точка > длина * 0.6:
        return кусок[: точка + 1]
    return кусок.rsplit(" ", 1)[0] + "…"


ШАБЛОН = """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title} — цена {цена_короткая}, {хвост} | Огонь Труба</title>
<meta name="description" content="{мета_описание}">
<meta name="robots" content="index, follow">
<meta name="theme-color" content="#0e1116">
<link rel="canonical" href="{url}">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🔥</text></svg>">

<meta property="og:type" content="product">
<meta property="og:site_name" content="Огонь Труба — дилер">
<meta property="og:locale" content="ru_RU">
<meta property="og:title" content="{title} — {цена_короткая} | Огонь Труба">
<meta property="og:description" content="{мета_описание}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{картинка_абс}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title} — {цена_короткая}">
<meta name="twitter:description" content="{мета_описание}">
<meta name="twitter:image" content="{картинка_абс}">

<script type="application/ld+json">
{ld}
</script>

<link rel="stylesheet" href="../css/style.css">
<style>
  .prod{{padding:34px 0 10px}}
  .crumbs{{font-size:13px;color:var(--muted);margin-bottom:18px}}
  .crumbs a:hover{{color:var(--accent)}}
  .prod-grid{{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);gap:30px;align-items:start}}
  .prod-photo{{background:var(--card);border:1px solid var(--line);border-radius:16px;overflow:hidden}}
  .prod-photo img{{width:100%;height:100%;max-height:520px;object-fit:cover}}
  .prod h1{{font-size:30px;line-height:1.2;margin:0 0 8px}}
  .kicker{{color:var(--accent2);font-weight:700;font-size:12.5px;letter-spacing:.05em;text-transform:uppercase}}
  .mprice{{font-size:30px;font-weight:800;margin:12px 0}}
  .mprice .rq{{color:var(--accent2);font-size:22px}}
  .ftag{{display:inline-block;background:rgba(255,107,43,.12);border:1px solid rgba(255,107,43,.35);
    color:var(--accent2);border-radius:999px;padding:4px 12px;font-size:12.5px;font-weight:700;margin:0 8px 8px 0}}
  .desc{{color:var(--muted);margin-top:12px}}
  .desc p{{margin:0 0 10px}}
  h2.sect{{font-size:19px;margin:26px 0 12px}}
  table.prodspecs{{width:100%;border-collapse:collapse;background:var(--card);
    border:1px solid var(--line);border-radius:12px;overflow:hidden}}
  table.prodspecs td{{padding:11px 14px;border-bottom:1px solid var(--line);font-size:14.5px}}
  table.prodspecs tr:last-child td{{border-bottom:0}}
  table.prodspecs td:first-child{{color:var(--muted);width:58%}}
  .hi td{{background:rgba(255,107,43,.07)}}
  .hi td:last-child{{font-weight:700;color:var(--accent2)}}
  .orderbox{{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:20px;margin-top:24px}}
  .orderbox .ot{{font-weight:800;font-size:16.5px}}
  .orderbox .od{{color:var(--muted);font-size:14px;margin:8px 0 16px}}
  .orderbox .row{{display:flex;gap:10px;flex-wrap:wrap}}
  .topshare{{margin:4px 0 14px}}
  .sharebox{{margin-top:26px;background:var(--card);border:1px dashed var(--line);border-radius:16px;padding:18px 20px}}
  .sharebox .st{{font-weight:800;font-size:15.5px}}
  .sharebox .sd{{color:var(--muted);font-size:13.5px;margin:6px 0 14px}}
  .sharebox .row{{display:flex;gap:10px;flex-wrap:wrap}}
  .sharebox .url{{display:block;margin-top:12px;font-size:13px;color:var(--accent2);word-break:break-all}}
  .btn.tg{{background:#2aabee;color:#fff}}
  .btn.wa{{background:#25d366;color:#fff}}
  .btn.vk{{background:#0077ff;color:#fff}}
  .btn.max{{background:#5b6cff;color:#fff}}
  .btn.avito{{background:#ff6163;color:#fff}}
  .note{{color:var(--muted);font-size:13px;margin-top:16px}}
  .siblings{{margin-top:28px}}
  .siblings a{{display:inline-block;background:var(--card);border:1px solid var(--line);border-radius:10px;
    padding:8px 13px;font-size:13.5px;margin:0 8px 8px 0;color:var(--muted)}}
  .siblings a:hover{{border-color:var(--accent);color:var(--accent)}}
  .prod-foot{{margin-top:44px;border-top:1px solid var(--line);padding:20px 0;color:var(--muted);font-size:13px}}
  @media (max-width:860px){{.prod-grid{{grid-template-columns:1fr}}.prod h1{{font-size:24px}}}}
</style>
</head>
<body>

<header class="topbar">
  <div class="wrap">
    <a class="logo" href="../index.html">
      <span class="flame">🔥</span>
      <span>Огонь Труба<small>официальный дилер · завод Омск</small></span>
    </a>
    <nav class="main">
      <a href="../index.html#catalog">← Весь каталог</a>
      <a href="../documents.html">Документы</a>
    </nav>
    <div class="cta-top">
      <a class="btn primary small" href="tel:{телефон_чистый}">📞 {телефон}</a>
    </div>
  </div>
</header>

<main class="wrap prod">
  <div class="crumbs"><a href="../index.html">Главная</a> · <a href="../index.html#catalog">{группа}</a> · {cat}</div>

  <div class="prod-grid">
    <div class="prod-photo"><img src="../{картинка}" alt="{title} — {cat}"></div>
    <div>
      <div class="kicker">{cat}</div>
      <h1>{title}</h1>
      <div class="mprice{класс_цены}">{цена_html}</div>
      <div>{теги}</div>
      <div class="topshare">
        <button class="btn ghost small" onclick="поделиться(this)">📤 Отправить ссылку</button>
      </div>
      <div class="desc"><p>{абзац_уникальный}</p><p>{описание}</p></div>
      <div class="orderbox">
        <div class="ot">Оформить заказ на {title}</div>
        <div class="od">Позвоните или напишите — подберём комплектацию и посчитаем доставку до вашего объекта.
          Отгружаем со склада завода в Омске любой ТК по России.</div>
        <div class="row">
          <a class="btn primary" href="tel:{телефон_чистый}">📞 Позвонить</a>
          <a class="btn ghost" href="mailto:{почта}?subject={тема_письма}">✉ Написать</a>
          <a class="btn ghost" href="https://wa.me/79284577359" target="_blank" rel="noopener">WhatsApp</a>
        </div>
      </div>
    </div>
  </div>

  {блок_характеристик}

  <div class="sharebox">
    <div class="st">📤 Отправить эту карточку клиенту или коллеге</div>
    <div class="sd">Ссылка ведёт прямо на этот товар — с фото, ценой, весом и габаритами.
      На телефоне кнопка откроет меню «Отправить» (WhatsApp, Telegram, почта — что установлено),
      на компьютере ссылка скопируется в буфер обмена.</div>
    <div class="row">
      <button class="btn primary" onclick="поделиться(this)">📤 Поделиться ссылкой</button>
      <a class="btn tg" href="https://t.me/share/url?url={url_код}&text={текст_код}" target="_blank" rel="noopener">✈️ Telegram</a>
      <a class="btn wa" href="https://wa.me/?text={текст_wa_код}" target="_blank" rel="noopener">WhatsApp</a>
      <a class="btn vk" href="{вк_ссылка}" target="_blank" rel="noopener">ВКонтакте</a>
      <button class="btn max" onclick="отправитьВMax(this)">💬 MAX</button>
      <button class="btn avito" onclick="отправитьВАвито(this)">🅰 Авито</button>
    </div>
    <a class="url" href="{url}">{url}</a>
  </div>

  <div class="note">Цены ориентировочные, актуальные уточняйте у менеджера. Заказы и оплата оформляются
    от имени производителя ООО «Огонь Труба». Вес и габариты — по паспорту изделия; если параметр не указан,
    его уточняем у завода.</div>

  {соседи}
</main>

<div class="wrap prod-foot">
  Огонь Труба · официальный дилер завода · {телефон} · {почта} · доставка по России ·
  <a href="../index.html#catalog">каталог</a> · <a href="../documents.html">документы и сертификаты</a>
</div>

<script>
/* «Поделиться»: на телефоне — системное меню (navigator.share), на компьютере — копирование.
   Порядок важен: navigator.share есть только в https и только в мобильных браузерах,
   поэтому сначала пробуем его, потом буфер обмена, потом prompt как последний вариант. */
function поделиться(кнопка){{
  var адрес = '{url}';
  var заголовок = document.title;
  var было = кнопка.textContent;
  function сказали(текст){{
    кнопка.textContent = текст;
    setTimeout(function(){{ кнопка.textContent = было; }}, 1800);
  }}
  if (navigator.share) {{
    navigator.share({{ title: заголовок, text: заголовок, url: адрес }})
      .catch(function(){{}});            // пользователь закрыл меню — это нормально, не ругаемся
    return;
  }}
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(адрес).then(function(){{ сказали('Ссылка скопирована ✓'); }},
      function(){{ window.prompt('Скопируйте ссылку:', адрес); }});
    return;
  }}
  window.prompt('Скопируйте ссылку:', адрес);
}}
function отправитьВMax(кнопка){{
  var текст = {текст_js};
  var адрес = 'https://max.ru/:share?text=' + encodeURIComponent(текст);
  var мобильный = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
  if (мобильный) {{                       // телефон: откроется экран «Отправить в MAX»
    window.open(адрес, '_blank');
    return;
  }}
  // компьютер: ссылка :share понимает только клиент MAX, в браузере она даёт 404,
  // поэтому копируем сообщение и открываем веб-клиент — останется вставить
  скопировать(текст, кнопка, 'Скопировано ✓ — вставьте в чат MAX');
  window.open('https://web.max.ru/', '_blank');
}}

function отправитьВАвито(кнопка){{
  // У Авито нет ссылки-шеринга: внешний текст в чат он не принимает.
  // Поэтому копируем текст и открываем веб-чаты Авито — вставить вручную.
  var текст = {текст_js};
  скопировать(текст, кнопка, 'Скопировано ✓ — вставьте в чат Авито');
  window.open('https://www.avito.ru/profile/messenger', '_blank');
}}

function скопировать(текст, кнопка, подпись){{
  var было = кнопка ? кнопка.textContent : '';
  function сказали(){{
    if (!кнопка) return;
    кнопка.textContent = подпись;
    setTimeout(function(){{ кнопка.textContent = было; }}, 2200);
  }}
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(текст).then(сказали, function(){{ window.prompt('Скопируйте текст:', текст); }});
    return;
  }}
  window.prompt('Скопируйте текст:', текст);
}}
</script>

<!-- Yandex.Metrika counter -->
<script type="text/javascript">
   (function(m,e,t,r,i,k,a){{m[i]=m[i]||function(){{(m[i].a=m[i].a||[]).push(arguments)}};
   m[i].l=1*new Date();
   for (var j = 0; j < document.scripts.length; j++) {{if (document.scripts[j].src === r) {{ return; }}}}
   k=e.createElement(t),a=e.getElementsByTagName(t)[0],k.async=1,k.src=r,a.parentNode.insertBefore(k,a)}})
   (window, document, "script", "https://mc.yandex.ru/metrika/tag.js?id=112425225", "ym");
   ym(112425225, "init", {{ clickmap:true, trackLinks:true, accurateTrackBounce:true }});
</script>
<noscript><div><img src="https://mc.yandex.ru/watch/112425225" style="position:absolute; left:-9999px;" alt=""></div></noscript>
<!-- /Yandex.Metrika counter -->

<script src="../js/celi.js" defer></script>
</body>
</html>
"""


def прочитать_данные():
    products_path = КОРЕНЬ / "products.json"
    товары = json.loads(products_path.read_text(encoding="utf-8"))

    data_js = КОРЕНЬ / "js" / "products-data.js"
    if data_js.exists():
        raw = data_js.read_text(encoding="utf-8")
        m = re.search(r"window\.PRODUCTS\s*=\s*", raw)
        if m:
            try:
                на_сайте = json.loads(raw[m.end():].strip().rstrip(";"))
                if на_сайте != товары:
                    print("⚠️  products.json и js/products-data.js различаются — "
                          "сайт берёт данные из products-data.js, сверьте перед выкладкой")
            except json.JSONDecodeError as ошибка:
                print("⚠️  не удалось разобрать js/products-data.js:", ошибка)
    return товары


def картинки():
    файл = КОРЕНЬ / "js" / "products-img.js"
    raw = файл.read_text(encoding="utf-8")
    m = re.search(r"window\.IMG_BY_URL\s*=\s*", raw)
    return json.loads(raw[m.end():].strip().rstrip(";")) if m else {}


def собрать_страницу(товар, slug, карта_картинок, все_товары):
    группа = товар.get("group") or ""
    cat = товар.get("cat") or группа
    название = товар.get("title") or slug
    цена_ог, цена_число = цена_текст(товар.get("price"))

    if цена_число:
        цена_html = f'<span class="now">{цена_ог}</span>'
        цена_короткая = цена_ог
    else:
        цена_html = f'<span class="rq">{цена_ог}</span>'
        цена_короткая = "по запросу"
    класс_цены = ""

    картинка = карта_картинок.get(товар.get("url") or "")
    if not картинка:
        картинка = {
            "Котлы": "img/cat/kotli.jpg",
            "Парогенераторы": "img/cat/parogener.jpg",
            "Горелки": "img/cat/gorelki.jpg",
            "Воздухонагреватели": "img/cat/vozduh.jpg",
        }.get(группа, "img/cat/kotli_work.jpg")
    картинка_абс = f"{БАЗА_САЙТА}/{картинка}"
    url = f"{БАЗА_САЙТА}/tovar/{slug}.html"

    строки = характеристики(товар)
    описание = обрезать(товар.get("desc") or "")
    if not описание:
        сводка = ", ".join(f"{п.lower()} {з}" for п, з in строки[:4])
        описание = f"{название} — {сводка}. Официальный дилер завода «Огонь Труба», доставка по России."

    # короткое описание для шеринга: цена + ключевые цифры, а не общий абзац завода
    факты = []
    for подпись, значение in строки:
        if подпись == "Мощность, кВт":
            факты.append(f"мощность {значение} кВт")
        elif подпись == "Расход топлива, л":
            факты.append(f"расход {значение} л/ч")
        elif подпись == "Вес":
            факты.append(f"вес {значение}")
        elif подпись.startswith("Габариты"):
            факты.append(f"габариты {значение}")
    описание_шеринга = f"{название} — {цена_короткая}"
    if факты:
        описание_шеринга += ": " + ", ".join(факты)
    описание_шеринга += ". Официальный дилер завода «Огонь Труба», доставка по России."

    # ── уникальные SEO-описание и абзац для карточки (22.12.2026) ────────────
    # Описание собирается из модели и цифр этой карточки — дублей среди 96 страниц нет.
    фраза = КАТ_ФРАЗЫ.get(группа, cat.lower() or "оборудование")
    мета_части = [f"{название} — {фраза}"]
    if факты:
        мета_части.append(", ".join(факты[:3]))
    мета_описание = " ".join(мета_части) if not факты else мета_части[0] + ": " + мета_части[1]
    мета_описание += f". Цена {цена_короткая}"
    if ГАРАНТИЯ.get(группа):
        мета_описание += f", гарантия {ГАРАНТИЯ[группа]}"
    мета_описание += ". Завод «Огонь Труба», доставка по России."
    мета_описание = обрезать(мета_описание, 200)

    продажа = КАТ_ПРОДАЖА.get(группа, "")
    абзац_уникальный = f"{название} — {фраза} завода «Огонь Труба»"
    if факты:
        абзац_уникальный += f": {', '.join(факты)}"
    абзац_уникальный += f". Цена {цена_короткая}."
    if продажа:
        абзац_уникальный += " " + продажа
    абзац_уникальный += (" Гарантия завода — " + ГАРАНТИЯ[группа] + ".") if ГАРАНТИЯ.get(группа) else ""
    абзац_уникальный += " Доставка по России транспортной компанией со склада завода в Омске."

    теги = []
    if товар.get("autotype"):
        теги.append(f'<span class="ftag">{esc(товар["autotype"])}</span>')
    if товар.get("fuel") and товар["fuel"] != "—":
        теги.append(f'<span class="ftag">Топливо: {esc(товар["fuel"])}</span>')

    # вес и габариты — отдельным блоком с подсветкой, если есть
    важные = {"Вес", "Габариты (Д×Ш×В)"}
    # в заголовок пишем только то, что реально есть в карточке
    есть_вес = any(п == "Вес" for п, _ in строки)
    есть_габариты = any(п.startswith("Габариты") for п, _ in строки)
    if есть_вес and есть_габариты:
        хвост = "вес, габариты и характеристики"
    elif есть_вес or есть_габариты:
        хвост = ("вес и характеристики" if есть_вес else "габариты и характеристики")
    else:
        хвост = "характеристики"
    if строки:
        тело = ""
        for подпись, значение in строки:
            класс = ' class="hi"' if подпись in важные else ""
            тело += f"<tr{класс}><td>{esc(подпись)}</td><td>{esc(значение)}</td></tr>"
        блок = ('<h2 class="sect">Характеристики</h2>'
                f'<table class="prodspecs">{тело}</table>')
    else:
        блок = ""

    # перелинковка: соседи по группе
    def мощность(т):
        try:
            return float(str((т.get("specs") or {}).get("Мощность, кВт", "0")).replace(",", "."))
        except ValueError:
            return 0.0

    соседи = sorted((т for т in все_товары
                     if т.get("group") == группа and т.get("title") != название),
                    key=мощность)
    блок_соседей = ""
    if соседи:
        ссылки = ""
        for т in соседи[:14]:
            s = транслит(т.get("title", ""))
            ссылки += f'<a href="{s}.html">{esc(т.get("title"))}</a>'
        блок_соседей = (f'<div class="siblings"><h2 class="sect">Другие модели «{esc(группа)}»</h2>'
                        f"{ссылки}</div>")

    ld = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": название,
        "category": cat,
        "brand": {"@type": "Brand", "name": "Огонь Труба"},
        "description": мета_описание,
        "image": [картинка_абс],
        "url": url,
        "additionalProperty": [{"@type": "PropertyValue", "name": п, "value": з}
                               for п, з in строки],
        "offers": {
            "@type": "Offer",
            "url": url,
            "priceCurrency": "RUB",
            "price": цена_число if цена_число else "0",
            "seller": {"@type": "Organization", "name": "ООО «Огонь Труба»",
                       "telephone": ТЕЛЕФОН},
        },
    }
    if not цена_число:
        ld["offers"].pop("price")

    return ШАБЛОН.format(
        title=esc(название),
        хвост=хвост,
        cat=esc(cat),
        группа=esc(группа),
        title_plain=esc(название),
        цена_ог=esc(цена_ог),
        цена_короткая=esc(цена_короткая),
        цена_html=цена_html,
        класс_цены=класс_цены,
        desc=esc(описание),
        мета_описание=esc(мета_описание),
        url=url,
        ld=json.dumps(ld, ensure_ascii=False, indent=2),
        картинка=картинка,
        картинка_абс=картинка_абс,
        теги="".join(теги),
        описание=esc(товар.get("desc") or описание),
        абзац_уникальный=esc(абзац_уникальный),
        телефон=ТЕЛЕФОН,
        телефон_чистый=ТЕЛЕФОН.replace(" ", ""),
        почта=ПОЧТА,
        тема_письма=esc(f"Заказ: {название}"),
        url_код=quote(url, safe=""),
        вк_ссылка="https://vk.com/share.php?url={}&title={}&image={}&description={}&noparse=true".format(
            quote(url, safe=""),
            quote(название, safe=""),
            quote(картинка_абс, safe=""),
            quote(описание_шеринга, safe=""),
        ),
        текст_js=json.dumps(f"{название} — {цена_короткая}. {url}", ensure_ascii=False),
        текст_код=quote(f"{название} — {цена_короткая}", safe=""),
        текст_wa_код=quote(f"{название} — {цена_короткая}. {url}", safe=""),
        блок_характеристик=блок,
        соседи=блок_соседей,
    )


def main():
    товары = прочитать_данные()
    карта_картинок = картинки()

    папка = КОРЕНЬ / "tovar"
    папка.mkdir(exist_ok=True)

    карта_ссылок = {}
    занятые = set()
    for товар in товары:
        slug = транслит(товар.get("title", ""))
        if slug in занятые:
            print("⚠️  повторяющийся адрес:", slug, "— добавляю номер")
            n = 2
            while f"{slug}-{n}" in занятые:
                n += 1
            slug = f"{slug}-{n}"
        занятые.add(slug)

        html = собрать_страницу(товар, slug, карта_картинок, товары)
        (папка / f"{slug}.html").write_text(html, encoding="utf-8")
        карта_ссылок[товар["title"]] = f"tovar/{slug}.html"

    (КОРЕНЬ / "js" / "product-pages.js").write_text(
        "window.PRODUCT_PAGES=" + json.dumps(карта_ссылок, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )

    # ── карта сайта: без неё новые страницы товаров медленно попадают в поиск ──
    сегодня = datetime.date.today().isoformat()
    адреса = [f"{БАЗА_САЙТА}/", f"{БАЗА_САЙТА}/documents.html"]
    адреса += [f"{БАЗА_САЙТА}/tovar/{slug}.html" for slug in sorted(занятые)]
    карта_сайта = ['<?xml version="1.0" encoding="UTF-8"?>',
                   '<urlset xmlns="http://www.sitemap.org/schemas/sitemap/0.9">'.replace(
                       "http://www.sitemap.org", "http://www.sitemaps.org")]
    for адрес in адреса:
        карта_сайта.append(f"  <url><loc>{адрес}</loc><lastmod>{сегодня}</lastmod></url>")
    карта_сайта.append("</urlset>")
    (КОРЕНЬ / "sitemap.xml").write_text("\n".join(карта_сайта) + "\n", encoding="utf-8")

    robots = КОРЕНЬ / "robots.txt"
    if not robots.exists():
        robots.write_text(
            "User-agent: *\nAllow: /\n\n"
            f"Sitemap: {БАЗА_САЙТА}/sitemap.xml\n", encoding="utf-8")

    print(f"✅ Готово: {len(карта_ссылок)} страниц в tovar/ + js/product-pages.js + sitemap.xml")


if __name__ == "__main__":
    sys.exit(main())
