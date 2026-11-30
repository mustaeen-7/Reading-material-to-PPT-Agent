'use strict';
/** Minimal, dependency-free syntax highlighter producing coloured runs per line. */

const KW = {
  cpp: ['void', 'int', 'bool', 'float', 'double', 'char', 'long', 'unsigned', 'const', 'if', 'else', 'for', 'while',
    'do', 'return', 'switch', 'case', 'break', 'continue', 'true', 'false', 'struct', 'class', 'static', 'byte',
    'uint8_t', 'uint16_t', 'uint32_t', 'String', 'auto', 'new', 'delete', 'nullptr', 'public', 'private'],
  python: ['def', 'class', 'import', 'from', 'as', 'if', 'elif', 'else', 'for', 'while', 'return', 'try', 'except',
    'finally', 'with', 'pass', 'break', 'continue', 'True', 'False', 'None', 'and', 'or', 'not', 'in', 'is', 'lambda',
    'yield', 'global', 'nonlocal', 'raise', 'assert', 'async', 'await', 'self'],
  bash: ['cd', 'ls', 'source', 'export', 'sudo', 'mkdir', 'touch', 'chmod', 'echo', 'cat', 'cp', 'mv', 'rm', 'git',
    'pip', 'pip3', 'python', 'python3', 'ros2', 'colcon', 'apt', 'if', 'then', 'fi', 'for', 'do', 'done'],
};
const TYPES = { cpp: ['void', 'int', 'bool', 'float', 'double', 'char', 'long', 'byte', 'String'] };

function langOf(l) {
  const s = (l || '').toLowerCase();
  if (['c', 'cpp', 'c++', 'arduino', 'ino', 'h'].includes(s)) return 'cpp';
  if (['py', 'python', 'python3', 'circuitpython', 'micropython'].includes(s)) return 'python';
  if (['bash', 'sh', 'shell', 'console', 'terminal', 'zsh'].includes(s)) return 'bash';
  return 'text';
}

/** Returns array of lines; each line is array of {text, kind}. */
function highlight(code, language) {
  const lang = langOf(language);
  const lines = code.replace(/\t/g, '    ').split('\n');
  if (lang === 'text') return lines.map(l => [{ text: l, kind: 'plain' }]);
  const kw = new Set(KW[lang]);
  const types = new Set(TYPES[lang] || []);
  const commentStart = lang === 'cpp' ? '//' : '#';
  return lines.map(line => {
    const out = [];
    let i = 0;
    const push = (text, kind) => { if (text) out.push({ text, kind }); };
    if (lang === 'cpp' && /^\s*#\s*(define|include|ifdef|ifndef|endif|pragma)/.test(line)) {
      const m = line.match(/^(\s*#\s*\w+)(.*)$/);
      push(m[1], 'preproc');
      line = m[2];
      i = 0;
    }
    while (i < line.length) {
      const rest = line.slice(i);
      if (rest.startsWith(commentStart) && !(lang === 'bash' && i > 0 && /\S/.test(line[i - 1]))) {
        push(rest, 'comment'); break;
      }
      let m;
      if ((m = rest.match(/^("([^"\\]|\\.)*"|'([^'\\]|\\.)*')/))) { push(m[0], 'string'); i += m[0].length; continue; }
      if ((m = rest.match(/^\d+(\.\d+)?/)) && !/[A-Za-z_]/.test(line[i - 1] || '')) { push(m[0], 'number'); i += m[0].length; continue; }
      if ((m = rest.match(/^[A-Za-z_][A-Za-z0-9_]*/))) {
        const w = m[0];
        const after = line.slice(i + w.length);
        let kind = 'plain';
        if (lang === 'bash') {
          const first = out.every(t => /^\s*$/.test(t.text) || t.kind === 'prompt');
          if (first && kw.has(w)) kind = 'keyword';
        } else if (types.has(w)) kind = 'type';
        else if (kw.has(w)) kind = 'keyword';
        else if (/^\s*\(/.test(after)) kind = 'function';
        else if (/^[A-Z][A-Z0-9_]+$/.test(w) && w.length > 1) kind = 'constant';
        push(w, kind); i += w.length; continue;
      }
      push(line[i], 'plain'); i += 1;
    }
    // merge adjacent plain runs
    const merged = [];
    for (const t of out) {
      const last = merged[merged.length - 1];
      if (last && last.kind === t.kind) last.text += t.text; else merged.push({ ...t });
    }
    return merged.length ? merged : [{ text: '', kind: 'plain' }];
  });
}

module.exports = { highlight, langOf };
