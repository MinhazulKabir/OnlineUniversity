(() => {
  const list = document.getElementById('test-question-list');
  const total = document.getElementById('id_questions-TOTAL_FORMS');
  const template = document.getElementById('test-question-template');
  if (!list || !total || !template) return;

  const updateCard = card => {
    const kind = card.querySelector('select[name$="-kind"]');
    if (!kind) return;
    const isMcq = kind.value === 'mcq';
    const needsExpectedAnswer = isMcq || kind.value === 'short';
    const choices = card.querySelector('.question-mcq-options');
    const answer = card.querySelector('.question-answer');
    if (choices) choices.hidden = !isMcq;
    if (answer) {
      answer.hidden = !needsExpectedAnswer;
      const label = answer.querySelector('label');
      const input = answer.querySelector('input');
      if (label) label.textContent = isMcq ? 'Correct option' : 'Expected short answer';
      if (input) input.placeholder = isMcq ? 'Enter one option exactly' : 'Enter the expected answer';
    }
  };
  const renumber = () => list.querySelectorAll('.question-card:not([hidden])').forEach((card, index) => {
    const label = card.querySelector('.test-question-number');
    if (label) label.textContent = index + 1;
  });

  document.getElementById('add-test-question')?.addEventListener('click', () => {
    const index = Number(total.value);
    const fragment = template.content.cloneNode(true);
    fragment.querySelectorAll('[name],[id],[for]').forEach(node => ['name', 'id', 'for'].forEach(attr => {
      if (node.hasAttribute(attr)) node.setAttribute(attr, node.getAttribute(attr).replaceAll('__prefix__', index));
    }));
    list.appendChild(fragment);
    updateCard(list.lastElementChild);
    total.value = index + 1;
    renumber();
  });
  list.addEventListener('change', event => {
    if (event.target.matches('select[name$="-kind"]')) updateCard(event.target.closest('.question-card'));
  });
  list.addEventListener('click', event => {
    if (!event.target.matches('.remove-question')) return;
    const card = event.target.closest('.question-card');
    const deletion = card.querySelector('input[name$="-DELETE"]');
    if (deletion && card.querySelector('input[name$="-id"]')) { deletion.checked = true; card.hidden = true; }
    else card.remove();
    renumber();
  });
  list.querySelectorAll('.question-card').forEach(updateCard);
})();
