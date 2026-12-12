(() => {
  const role = document.getElementById('id_role');
  if (!role) return;
  const department = document.querySelector('.field-department');
  const faculty = document.querySelector('.field-faculty');
  const course = document.querySelector('.field-teacher_course');
  const update = () => {
    const value = role.value;
    const isTeacher = value === 'teacher';
    const isDean = value === 'dean';
    if (department) department.hidden = value === 'admin' || isTeacher || isDean || !['head', 'student'].includes(value);
    if (faculty) faculty.hidden = value !== 'dean';
    if (course) course.hidden = !isTeacher;
  };
  role.addEventListener('change', update);
  update();
})();
