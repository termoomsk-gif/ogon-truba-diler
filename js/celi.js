// celi.js — цели Яндекс.Метрики «Огонь Труба» (счётчик 112425225).
// Зачем: автоматические цели считают только клики по телефону и почте, а клиенты чаще пишут
// в мессенджеры и заполняют форму. Этот файл отправляет событие при клике по нужной кнопке,
// а в Метрике заведены цели-события с такими же идентификаторами:
//   whatsapp, telegram, max, click_phone, form_open
// Подключён на index.html, documents.html и во всех карточках товара (tovar/*.html).
(function () {
  var СЧЁТЧИК = 112425225;
  var ЦЕЛИ = [
    { шаблон: /wa\.me|whatsapp/i,   цель: 'whatsapp' },
    { шаблон: /t\.me|telegram/i,    цель: 'telegram' },
    { шаблон: /max\.ru/i,           цель: 'max' },
    { шаблон: /^tel:/i,             цель: 'click_phone' },
    { шаблон: /forms\.yandex\.ru/i, цель: 'form_open' }
  ];
  function отправить(цель) {
    try {
      if (typeof window.ym === 'function') window.ym(СЧЁТЧИК, 'reachGoal', цель);
    } catch (e) { /* счётчик заблокирован — молчим */ }
  }
  document.addEventListener('click', function (событие) {
    var цель = событие.target && событие.target.closest ? событие.target.closest('a,button') : null;
    if (!цель) return;
    var текст = (цель.getAttribute('href') || '') + ' ' + (цель.textContent || '');
    for (var i = 0; i < ЦЕЛИ.length; i++) {
      if (ЦЕЛИ[i].шаблон.test(текст)) { отправить(ЦЕЛИ[i].цель); break; }
    }
  }, true);
})();
