(() => {
  const content = document.getElementById('id_content_html');
  const form = document.getElementById('lesson-form');
  const total = document.getElementById('id_questions-TOTAL_FORMS');
  const list = document.getElementById('question-list');
  const template = document.getElementById('question-template');
  if (!content || !form || !total || !list || !template) return;

  let editor = null;
  if (window.Quill) {
    try {
      editor = new Quill('#editor', {theme: 'snow', modules: {toolbar: [[{header: [1, 2, 3, false]}], ['bold', 'italic', 'underline', 'strike'], [{list: 'ordered'}, {list: 'bullet'}], ['blockquote', 'code-block'], ['link'], ['clean']]}});
      if (content.value) editor.root.innerHTML = content.value;
      content.required = false;
      content.classList.add('editor-enhanced');
    } catch (error) { console.error('Rich text editor could not be initialized.', error); }
  }

  const updateCard = card => {
    const kind = card.querySelector('select[name$="-kind"]');
    const mcq = card.querySelector('.question-mcq-options');
    const answer = card.querySelector('input[name$="-correct_answer"]');
    if (!kind) return;
    const isMcq = kind.value === 'mcq';
    if (mcq) mcq.hidden = !isMcq;
    if (answer) {
      const label = card.querySelector(`label[for="${answer.id}"]`);
      if (label) label.textContent = isMcq ? 'Correct option' : 'Expected short answer';
      answer.placeholder = isMcq ? 'Enter one option exactly' : 'Enter the answer students must submit';
    }
  };
  const renumber = () => list.querySelectorAll('.question-card:not([hidden])').forEach((card, index) => {
    const label = card.querySelector('.question-number');
    if (label) label.textContent = index + 1;
  });

  document.getElementById('add-question')?.addEventListener('click', () => {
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
  list.addEventListener('click', event => {
    if (!event.target.matches('.remove-question')) return;
    const card = event.target.closest('.question-card');
    const deletion = card.querySelector('input[name$="-DELETE"]');
    if (deletion && card.querySelector('input[name$="-id"]')) { deletion.checked = true; card.hidden = true; }
    else card.remove();
    renumber();
  });
  list.addEventListener('change', event => {
    if (event.target.matches('select[name$="-kind"]')) updateCard(event.target.closest('.question-card'));
  });
  list.querySelectorAll('.question-card').forEach(updateCard);
  form.addEventListener('submit', event => {
    if (editor) {
      content.value = editor.root.innerHTML;
      if (!editor.getText().trim()) { event.preventDefault(); window.alert('Lecture content is required.'); return; }
    }
    if (!list.querySelector('.question-card:not([hidden])')) { event.preventDefault(); window.alert('Add at least one end question.'); }
  });
})();
