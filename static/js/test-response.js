(() => {
  const form = document.getElementById('student-test-form');
  if (!form) return;
  const editors = [];
  if (window.Quill) {
    form.querySelectorAll('.rich-editor[data-answer-id]').forEach(host => {
      const textarea = document.getElementById(host.dataset.answerId);
      if (!textarea) return;
      try {
        const editor = new Quill(host, {theme: 'snow', modules: {toolbar: [[{header: [1, 2, 3, false]}], ['bold', 'italic', 'underline', 'strike'], [{list: 'ordered'}, {list: 'bullet'}], ['blockquote', 'code-block'], ['link'], ['clean']]}});
        textarea.required = false;
        textarea.classList.add('editor-enhanced');
        editors.push({editor, textarea});
      } catch (error) { console.error('Rich text editor could not be initialized.', error); }
    });
  }
  form.addEventListener('submit', event => {
    for (const item of editors) {
      item.textarea.value = item.editor.root.innerHTML;
      if (!item.editor.getText().trim()) {
        event.preventDefault();
        window.alert('Please answer every long-answer question.');
        return;
      }
    }
  });
})();
