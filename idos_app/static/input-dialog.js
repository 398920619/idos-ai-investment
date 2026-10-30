/* Local input dialogs; no native prompt and no writes until explicit submission. */
(() => {
 'use strict';
 let current = null, sequence = 0;
 const make = (tag, text) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
 };
 function open({title, description, fields, submitText = '保存', onSubmit}) {
  if (current) { current.focus(); return Promise.resolve(false); }
  return new Promise(resolve => {
   const previous = document.activeElement, dialog = make('dialog'), form = make('form');
   const prefix = 'idos-input-dialog-' + (++sequence), heading = make('h2', title);
   dialog.className = 'idos-input-dialog';
   dialog.setAttribute('aria-labelledby', prefix + '-title'); heading.id = prefix + '-title';
   form.noValidate = true; form.autocomplete = 'off'; form.name = prefix;
   form.append(heading);
   if (description) { const note = make('p', description); note.id = prefix + '-description'; form.append(note); dialog.setAttribute('aria-describedby', note.id); }
   const inputs = new Map();
   for (const field of fields) {
    const label = make('label'), caption = make('span', field.label), input = make(field.multiline ? 'textarea' : 'input');
    input.id = prefix + '-field-' + field.key; input.name = input.id;
    if (field.multiline) input.rows = 5;
    else input.type = field.type || 'text';
    input.value = field.value ?? '';
    input.required = field.required !== false;
    if (input.type === 'number') input.step = 'any';
    if (field.maxLength) input.maxLength = field.maxLength;
    label.htmlFor = input.id; label.append(caption, input); form.append(label);
    inputs.set(field.key, input);
   }
   const error = make('p'), actions = make('div'), cancel = make('button', '取消'), submit = make('button', submitText);
   error.className = 'idos-input-dialog-error'; error.setAttribute('role', 'alert');
   actions.className = 'idos-input-dialog-actions'; cancel.type = 'button'; submit.type = 'submit'; submit.className = 'idos-input-dialog-primary';
   actions.append(cancel, submit); form.append(error, actions); dialog.append(form);
   let busy = false, closed = false;
   const focus = () => (inputs.values().next().value || submit).focus();
   const finish = saved => {
    if (closed) return; closed = true;
    if (dialog.open && typeof dialog.close === 'function') dialog.close();
    dialog.remove(); current = null;
    if (previous?.isConnected) previous.focus();
    resolve(saved);
   };
   cancel.onclick = () => { if (!busy) finish(false); };
   dialog.addEventListener('cancel', event => { event.preventDefault(); if (!busy) finish(false); });
   dialog.addEventListener('keydown', event => {
    if (event.key === 'Escape') { event.preventDefault(); if (!busy) finish(false); }
    if (event.key !== 'Tab') return;
    const enabled = [...inputs.values(), cancel, submit].filter(node => !node.disabled);
    if (!enabled.length) { event.preventDefault(); return; }
    const first = enabled[0], last = enabled[enabled.length - 1];
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
   });
   form.onsubmit = async event => {
    event.preventDefault(); if (busy || closed) return;
    const values = {}; error.textContent = '';
    for (const field of fields) {
     const input = inputs.get(field.key), value = input.value.trim();
     if (input.required && !value) { error.textContent = '请填写' + field.label; input.focus(); return; }
     if (field.type === 'number' && value && !Number.isFinite(Number(value))) { error.textContent = field.label + '必须为有限数值'; input.focus(); return; }
     values[field.key] = value;
    }
    busy = true; form.setAttribute('aria-busy', 'true');
    for (const node of [...inputs.values(), cancel, submit]) node.disabled = true;
    submit.textContent = '正在保存…';
    try { await onSubmit(values); finish(true); }
    catch (failure) {
     error.textContent = '保存未完成：' + (failure?.message || '请求失败') + '。输入已保留，请重试。';
     busy = false; form.removeAttribute('aria-busy');
     for (const node of [...inputs.values(), cancel, submit]) node.disabled = false;
     submit.textContent = submitText; submit.focus();
    }
   };
   document.body.append(dialog); current = {focus};
   try {
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else { dialog.setAttribute('open', ''); dialog.setAttribute('role', 'dialog'); dialog.setAttribute('aria-modal', 'true'); }
   } catch (failure) { dialog.remove(); current = null; throw failure; }
   focus();
  });
 }
 window.IDOSInputDialog = {open};
})();
