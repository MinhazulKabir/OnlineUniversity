(() => {
  const editors = [];
  if (window.Quill) {
    document.querySelectorAll('.catalog-rich-editor[data-input]').forEach(host => {
      const textarea = document.getElementById(host.dataset.input);
      if (!textarea) return;
      try {
        const editor = new Quill(host, {
          theme: 'snow',
          modules: {toolbar: [[{header: [1, 2, 3, false]}], ['bold', 'italic', 'underline', 'strike'],
            [{list: 'ordered'}, {list: 'bullet'}], ['blockquote', 'code-block'], ['link'], ['clean']]},
        });
        if (textarea.value) editor.root.innerHTML = textarea.value;
        textarea.required = false;
        textarea.classList.add('editor-enhanced');
        editors.push({editor, textarea});
      } catch (error) {
        console.error('Rich text editor could not be initialized.', error);
      }
    });
  }
  const form = document.querySelector('form[data-rich-text-form]');
  if (form) form.addEventListener('submit', () => {
    editors.forEach(({editor, textarea}) => { textarea.value = editor.root.innerHTML; });
  });
})();
