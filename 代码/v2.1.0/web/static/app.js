/* 英语对话练习 · 前端逻辑（无框架，直接操作 DOM） */

const KEY_PLAYER = 'etq_player_id';

const state = {
  meta: null,
  scenes: [],
  scene: null,
  difficulty: '2',
  mode: 'choice',
  session: null,
  sessionSceneId: '',
  lastResult: null,
  roleplay: { scene: null, messages: [] },
  busy: false,
};

const $ = (id) => document.getElementById(id);

/* ---------------- 基础工具 ---------------- */

function playerId() {
  let id = localStorage.getItem(KEY_PLAYER);
  if (!id) {
    id = (crypto.randomUUID && crypto.randomUUID()) || 'p-' + Date.now() + '-' + Math.random().toString(16).slice(2);
    localStorage.setItem(KEY_PLAYER, id);
  }
  return id;
}

async function api(path, options = {}) {
  const headers = Object.assign({ 'X-Player-Id': playerId() }, options.headers || {});
  if (options.body) headers['Content-Type'] = 'application/json';
  const response = await fetch(path, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : '请求失败，请稍后再试';
    throw new Error(detail);
  }
  return data;
}

let toastTimer = null;
function toast(message) {
  const node = $('toast');
  node.textContent = message;
  node.classList.remove('hidden');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.add('hidden'), 2400);
}

// 滚到页面底部，避免新消息被顶栏挡住
function scrollToBottom() {
  window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'smooth' });
}

function setView(name) {
  ['home', 'game', 'result', 'rank', 'me', 'ai'].forEach((view) => {
    $('view-' + view).classList.toggle('hidden', view !== name);
  });
  document.querySelectorAll('.tab').forEach((tab) => {
    tab.classList.toggle('active', tab.dataset.view === name);
  });
  document.querySelector('.tabbar').style.display = (name === 'game' || name === 'ai') ? 'none' : 'flex';
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

/* ---------------- 首页 ---------------- */

async function loadMeta() {
  state.meta = await api('/api/meta');
  $('subtitle').textContent = `English Talk Quest · v${state.meta.version}`;
  $('hero-stats').innerHTML = [
    `<div><b>${state.meta.scene_count}</b>场景</div>`,
    `<div><b>${state.meta.turn_count}</b>轮对话</div>`,
    `<div><b>${state.meta.ai_enabled ? '已开' : '未配'}</b>AI 点评</div>`,
  ].join('');
  renderDifficultyChips();
}

function renderDifficultyChips() {
  const box = $('chips-difficulty');
  box.innerHTML = '';
  state.meta.difficulties.forEach((item) => {
    const button = document.createElement('button');
    button.className = 'chip' + (item.key === state.difficulty ? ' active' : '');
    button.textContent = `${item.name} · ${item.option_count} 选项`;
    button.title = `机会 ${item.lives} 次${item.show_hint ? '，有提示' : '，无提示'}`;
    button.onclick = () => {
      state.difficulty = item.key;
      renderDifficultyChips();
    };
    box.appendChild(button);
  });
}

async function loadScenes() {
  const data = await api('/api/scenes');
  state.scenes = data.scenes;
  const list = $('scene-list');
  list.innerHTML = '';
  state.scenes.forEach((scene) => {
    const card = document.createElement('div');
    card.className = 'scene' + (scene.unlocked ? '' : ' locked');
    const bestText = scene.best ? `最高 ${scene.best}/${scene.full}` : '未开始';
    card.innerHTML = `
      <div class="scene-icon">${scene.unlocked ? scene.icon : '🔒'}</div>
      <div class="scene-main">
        <div class="scene-name">${scene.name}${scene.ai ? '<span class="tag-ai">AI</span>' : ''}<small>${scene.name_en}</small></div>
        <div class="scene-meta">
          <span>${'★'.repeat(scene.level)}${'☆'.repeat(3 - scene.level)}</span>
          <span>${scene.turns} 轮</span>
        </div>
      </div>
      <div class="scene-best ${scene.best ? '' : 'dim'}">${bestText}</div>`;
    card.onclick = () => {
      if (!scene.unlocked) {
        toast('先练到前一关 60% 才能解锁这里');
        return;
      }
      openSheet(scene);
    };
    list.appendChild(card);
  });
}

/* ---------------- 设置面板 ---------------- */

function openSheet(scene) {
  state.scene = scene;
  $('sheet-title').textContent = scene.name;
  $('sheet-sub').textContent = scene.name_en;
  $('sheet-goal').textContent = `目标：${scene.goal}　情境：${scene.setting}`;
  $('sheet').classList.remove('hidden');
}

function closeSheet() {
  $('sheet').classList.add('hidden');
}

/* ---------------- 游戏 ---------------- */

async function startSession() {
  if (!state.scene || state.busy) return;
  state.busy = true;
  try {
    const data = await api('/api/session', {
      method: 'POST',
      body: JSON.stringify({ scene_id: state.scene.id, difficulty: state.difficulty, mode: state.mode }),
    });
    state.session = data;
    state.sessionSceneId = data.scene_id;
    closeSheet();
    $('chat').innerHTML = '';
    $('answer-area').innerHTML = '';
    setView('game');
    $('game-score').textContent = '0 分';
    $('game-lives').textContent = '❤'.repeat(data.lives);
    $('progress-bar').style.width = '0%';
    addSys(`场景：${data.setting}　对手：${data.npc}`);
    renderTurn(data.turn, true);
  } catch (error) {
    toast(error.message);
  } finally {
    state.busy = false;
  }
}

function addBubble(kind, text, who) {
  const node = document.createElement('div');
  node.className = 'bubble ' + kind;
  if (who) {
    const label = document.createElement('div');
    label.className = 'who';
    label.textContent = who;
    node.appendChild(label);
  }
  node.appendChild(document.createTextNode(text));
  $('chat').appendChild(node);
  scrollToBottom();
  return node;
}

function addSys(text) {
  addBubble('sys', text);
}

function renderTurn(turn, first) {
  const session = state.session;
  $('progress-bar').style.width = `${((turn.index - 1) / turn.total) * 100}%`;
  addBubble('npc', turn.npc, `第 ${turn.index}/${turn.total} 轮`);
  if (turn.hint) addSys('提示：' + turn.hint);

  const area = $('answer-area');
  area.innerHTML = '';

  if (session.mode === 'typing') {
    const box = document.createElement('div');
    box.className = 'typing-box';
    const input = document.createElement('textarea');
    input.placeholder = '用英文回答，写完整句子';
    input.rows = 2;
    const send = document.createElement('button');
    send.className = 'btn primary';
    send.textContent = '发送';
    const submit = () => {
      const text = input.value.trim();
      if (text) submitAnswer({ text });
    };
    send.onclick = submit;
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && (event.metaKey || event.ctrlKey || !event.shiftKey)) {
        event.preventDefault();
        submit();
      }
    });
    box.appendChild(input);
    box.appendChild(send);
    area.appendChild(box);
    if (!first) setTimeout(() => input.focus(), 150);
  } else {
    (turn.options || []).forEach((option, index) => {
      const button = document.createElement('button');
      button.className = 'opt';
      button.innerHTML = `<span class="tag">${'ABCD'[index]}</span>${option.text}`;
      button.onclick = () => submitAnswer({ choice_index: index });
      area.appendChild(button);
    });
  }
}

function lockAnswers() {
  $('answer-area').querySelectorAll('button, textarea').forEach((node) => {
    node.disabled = true;
  });
}

async function submitAnswer(payload) {
  if (state.busy || !state.session) return;
  state.busy = true;
  lockAnswers();

  const chosen = payload.text !== undefined
    ? payload.text
    : (state.session.turn.options[payload.choice_index] || {}).text;
  if (chosen) addBubble('me', chosen);

  try {
    const data = await api('/api/answer', {
      method: 'POST',
      body: JSON.stringify({ session_id: state.session.session_id, ...payload }),
    });

    $('game-lives').textContent = data.lives > 0 ? '❤'.repeat(data.lives) : '💔';
    const total = state.session.score + data.score;
    $('game-score').textContent = `${total} 分`;

    const card = document.createElement('div');
    card.className = 'feedback';
    const cls = data.score >= 10 ? 's10' : data.score >= 7 ? 's7' : data.score >= 3 ? 's3' : 's0';
    let html = `<div class="score-line"><span class="score ${cls}">+${data.score} 分</span>${data.combo > 1 ? `<span class="tip">连击 ×${data.combo}</span>` : ''}</div><div>${data.comment}</div>`;
    if (data.best) html += `<div class="best">参考说法：<b>${data.best}</b></div>`;
    if (data.issues && data.issues.length) {
      html += '<ul>' + data.issues.map((issue) => `<li>${issue.wrong} → ${issue.right}（${issue.explain}）</li>`).join('') + '</ul>';
    }
    card.innerHTML = html;
    $('chat').appendChild(card);
    scrollToBottom();

    state.session.score = total;
    if (data.result) {
      state.session.lives = data.lives;
      setTimeout(() => showResult(data.result), 900);
    } else if (data.next) {
      state.session = data.next;
      state.session.score = total;
      setTimeout(() => {
        $('answer-area').innerHTML = '';
        renderTurn(data.next.turn, false);
      }, 850);
    }
  } catch (error) {
    toast(error.message);
    const area = $('answer-area');
    area.querySelectorAll('button, textarea').forEach((node) => (node.disabled = false));
  } finally {
    state.busy = false;
  }
}

/* ---------------- 结算 ---------------- */

function showResult(result) {
  state.lastResult = result;
  $('result-ai').classList.add('hidden');
  $('result-ai').innerHTML = '';
  $('result-stars').textContent = '★'.repeat(result.stars) + '☆'.repeat(5 - result.stars);
  $('result-score').textContent = result.score;
  $('result-full').textContent = ` / ${result.max_score}`;
  $('result-rate').textContent = `得分率 ${Math.round(result.rate * 100)}%　${result.passed ? '已通关' : '未达 60%'}`;
  $('result-rows').innerHTML = [
    `<div class="result-row"><span>最高连击</span><b>×${result.best_combo}</b></div>`,
    `<div class="result-row"><span>本场景最好成绩</span><b>${result.best} 分</b></div>`,
    result.unlocked
      ? `<div class="result-row"><span>新解锁</span><b>${result.unlocked.icon} ${result.unlocked.name}</b></div>`
      : '',
  ].join('');

  const review = $('result-review');
  review.innerHTML = '<div class="section-title"><span>逐轮回看</span></div>';
  result.records.forEach((record) => {
    const item = document.createElement('div');
    item.className = 'review-item';
    item.innerHTML = `<div class="rv-npc">${record.turn}. ${record.npc}</div><div>你：${record.answer}</div><div class="rv-best">参考：${record.best}</div>`;
    review.appendChild(item);
  });

  $('progress-bar').style.width = '100%';
  setView('result');
  refreshSideViews();
}

/* ---------------- 排行榜 / 我的 ---------------- */

async function loadRank() {
  const data = await api('/api/leaderboard');
  const list = $('rank-list');
  if (!data.entries.length) {
    list.innerHTML = '<div class="about">还没有记录，去练一局吧。</div>';
    return;
  }
  list.innerHTML = data.entries.map((entry, index) => `
    <div class="rank-row">
      <div class="rank-no">${index + 1}</div>
      <div class="rank-main">${entry.scene}<br><small>${entry.difficulty} · ${entry.mode} · ${entry.time}</small></div>
      <div class="rank-score">${entry.score}/${entry.max_score}</div>
    </div>`).join('');
}

async function loadMe() {
  const data = await api('/api/progress');
  const unlocked = data.unlocked.length;
  $('me-stats').innerHTML = `
    <div class="stat"><b>${data.total_rounds}</b><span>练习局数</span></div>
    <div class="stat"><b>${unlocked}</b><span>已解锁场景</span></div>
    <div class="stat"><b>${data.total_best}</b><span>累计最好分</span></div>`;
}

function refreshSideViews() {
  loadScenes().catch(() => {});
  loadMe().catch(() => {});
}

/* ---------------- AI 增强 ---------------- */

function aiOffHint() {
  return '服务端没配大模型密钥，AI 功能自动关闭；离线练习和判分完全不受影响';
}

async function aiReview() {
  if (!state.meta || !state.meta.ai_enabled) {
    toast(aiOffHint());
    return;
  }
  const records = (state.lastResult && state.lastResult.records) || [];
  if (!records.length) return;
  const weakest = records.reduce((sum, item) => (item.score < sum.score ? item : sum), records[0]);
  const box = $('result-ai');
  box.classList.remove('hidden');
  box.innerHTML = '<div class="ai-label">AI 助教 · 正在看你的回答</div>稍等，正在生成点评……';

  try {
    const data = await api('/api/ai/review', {
      method: 'POST',
      body: JSON.stringify({
        scene_id: state.sessionSceneId,
        npc_line: weakest.npc,
        answer: weakest.answer,
        reference: weakest.best,
      }),
    });
    box.innerHTML = `<div class="ai-label">AI 助教 · 第 ${weakest.turn} 轮点评（这局最低分的一句）</div>${data.review}`;
  } catch (error) {
    box.innerHTML = `<div class="ai-label">AI 助教</div>${error.message}`;
  }
}

function addAiBubble(kind, text, who) {
  const node = document.createElement('div');
  node.className = 'bubble ' + kind;
  if (who) {
    const label = document.createElement('div');
    label.className = 'who';
    label.textContent = who;
    node.appendChild(label);
  }
  node.appendChild(document.createTextNode(text));
  $('ai-chat').appendChild(node);
  scrollToBottom();
  return node;
}

function openRoleplay(scene) {
  if (!state.meta || !state.meta.ai_enabled) {
    toast(aiOffHint());
    return;
  }
  state.roleplay = { scene, messages: [] };
  closeSheet();
  $('ai-scene-name').textContent = scene.name;
  $('ai-scene-npc').textContent = `AI 扮演 ${scene.npc} · 开放式对话，不计分`;
  $('ai-chat').innerHTML = '';
  $('ai-input').value = '';
  setView('ai');
  sendRoleplay('');
}

async function sendRoleplay(text) {
  const roleplay = state.roleplay;
  if (!roleplay.scene) return;
  text = (text || '').trim();
  if (text) {
    addAiBubble('me', text);
    roleplay.messages.push({ role: 'user', content: text });
  }
  const thinking = addAiBubble('sys', '对方正在打字…');

  try {
    const data = await api('/api/ai/roleplay', {
      method: 'POST',
      body: JSON.stringify({
        scene_id: roleplay.scene.id,
        messages: roleplay.messages.length ? roleplay.messages : [{ role: 'user', content: 'Please start the conversation in character.' }],
      }),
    });
    thinking.remove();
    roleplay.messages.push({ role: 'assistant', content: data.reply });
    addAiBubble('npc', data.reply, roleplay.scene.npc);
  } catch (error) {
    thinking.remove();
    addAiBubble('sys', error.message);
  }
}

async function generateScene() {
  if (!state.meta || !state.meta.ai_enabled) {
    toast(aiOffHint());
    return;
  }
  const input = $('ai-theme');
  const theme = input.value.trim();
  if (!theme) {
    toast('先写一个想练的主题');
    return;
  }
  const button = $('btn-ai-scene');
  button.disabled = true;
  button.textContent = '生成中…';

  try {
    const data = await api('/api/ai/scene', {
      method: 'POST',
      body: JSON.stringify({ theme, level: 2 }),
    });
    input.value = '';
    toast(`已生成「${data.scene.name}」，${data.scene.turns} 轮，可以直接开练`);
    await loadScenes();
  } catch (error) {
    toast(error.message);
  } finally {
    button.disabled = false;
    button.textContent = '生成';
  }
}

/* ---------------- 事件绑定 ---------------- */

function bindEvents() {
  document.querySelectorAll('.tab').forEach((tab) => {
    tab.onclick = () => {
      const view = tab.dataset.view;
      setView(view);
      if (view === 'rank') loadRank().catch((error) => toast(error.message));
      if (view === 'me') loadMe().catch((error) => toast(error.message));
      if (view === 'home') refreshSideViews();
    };
  });

  $('sheet-close').onclick = closeSheet;
  $('sheet').querySelector('.sheet-mask').onclick = closeSheet;
  $('btn-start').onclick = startSession;

  document.querySelectorAll('#chips-mode .chip').forEach((chip) => {
    chip.onclick = () => {
      state.mode = chip.dataset.mode;
      document.querySelectorAll('#chips-mode .chip').forEach((item) => item.classList.toggle('active', item === chip));
    };
  });

  $('btn-quit').onclick = () => {
    if (confirm('退出本局？当前进度不会保存。')) {
      state.session = null;
      setView('home');
      refreshSideViews();
    }
  };

  $('btn-again').onclick = () => {
    setView('home');
    if (state.scene) startSession();
  };

  $('btn-back').onclick = () => {
    setView('home');
    refreshSideViews();
  };

  $('btn-help').onclick = () => {
    toast('选一个场景 → 选难度 → 每轮挑一句最合适的回应，60% 通关并解锁下一关');
  };

  // AI 增强入口
  $('btn-ai-review').onclick = aiReview;
  $('btn-ai-chat').onclick = () => {
    if (state.scene) openRoleplay(state.scene);
  };
  $('btn-ai-scene').onclick = generateScene;
  $('ai-theme').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      generateScene();
    }
  });
  $('btn-ai-back').onclick = () => {
    state.roleplay = { scene: null, messages: [] };
    setView('home');
    refreshSideViews();
  };
  const sendAi = () => {
    const input = $('ai-input');
    const text = input.value.trim();
    if (!text) return;
    input.value = '';
    sendRoleplay(text);
  };
  $('btn-ai-send').onclick = sendAi;
  $('ai-input').addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      sendAi();
    }
  });
}

/* ---------------- 启动 ---------------- */

(async function init() {
  bindEvents();
  try {
    await loadMeta();
    await loadScenes();
  } catch (error) {
    $('scene-list').innerHTML = `<div class="about">加载失败：${error.message}</div>`;
  }
})();
