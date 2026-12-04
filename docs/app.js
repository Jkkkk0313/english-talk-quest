/* 英语对话练习 · GitHub Pages 静态版
 *
 * 判分规则、计分档位、语法规则与 FastAPI 版完全一致，
 * 区别只有一处：数据不再走后端，全部在本机浏览器完成。
 * AI 三个能力仍然通过 HTTP 调用后端，地址在「我的」里配置，不配就一直纯离线。
 */

const SCORE_BEST = 10;
const SCORE_GOOD = 7;
const SCORE_WEAK = 3;
const SCORE_BAD = 0;
const PASS_RATE = 0.6;

const DIFFICULTIES = {
  '1': { name: '轻松', option_count: 4, lives: 4, show_hint: true },
  '2': { name: '标准', option_count: 3, lives: 3, show_hint: true },
  '3': { name: '挑战', option_count: 2, lives: 2, show_hint: false },
};

// 与 grammar.py 的 RULES 一一对应，替换串用 JS 的 $1 写法
const RULES = [
  [/\bi\b/g, 'I', '第一人称代词 I 在任何位置都要大写。'],
  [/\bI want\b/g, "I'd like", "点单、请求场景用 I'd like 比 I want 更礼貌。"],
  [/\bI am agree\b/g, 'I agree', 'agree 本身是动词，前面不加 am。'],
  [/\bHow much it cost\b/g, 'How much does it cost', '特殊疑问句需要助动词 does。'],
  [/\b(tell me|know)\s+where\s+(is|are)\s+the\b/g, '$1 where the', '间接疑问句要用陈述语序：where the museum is。'],
  [/\bmore better\b/g, 'better', 'better 已经是比较级，不再加 more。'],
  [/\bdiscuss about\b/g, 'discuss', 'discuss 是及物动词，后面不加 about。'],
  [/\bI very like\b/g, 'I really like', 'very 不能直接修饰动词，程度副词用 really。'],
  [/\bopen the light\b/g, 'turn on the light', '开灯是 turn on the light，不是 open。'],
  [/\bI have (\d+) years? old\b/g, 'I am $1 years old', '年龄用 be 动词：I am 20 years old。'],
  [/\baccording to my opinion\b/g, 'in my opinion', '固定说法是 in my opinion。'],
  [/\blook forward to meet\b/g, 'look forward to meeting', 'look forward to 后面接动名词。'],
  [/ {2,}/g, ' ', '句中保留一个空格即可。'],
];

const KEY_PLAYER = 'etq_player_id';
const KEY_PROGRESS = 'etq_progress';
const KEY_BOARD = 'etq_board';
const KEY_AI_SCENES = 'etq_ai_scenes';
const KEY_AI_BASE = 'etq_ai_base';
const KEY_AI_CFG = 'etq_ai_cfg';
const ARK_ENDPOINT = 'https://ark.cn-beijing.volces.com/api/v3/chat/completions';
const DEFAULT_MODEL = 'doubao-seed-1-6-250615';

const $ = (id) => document.getElementById(id);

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

/* ---------------- 本地存储 ---------------- */

function readStore(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (error) {
    return fallback;
  }
}

function writeStore(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch (error) {
    /* 隐私模式下写入失败，本局照常能玩 */
  }
}

function playerId() {
  let id = localStorage.getItem(KEY_PLAYER);
  if (!id) {
    id = (crypto.randomUUID && crypto.randomUUID()) || 'p-' + Date.now() + '-' + Math.random().toString(16).slice(2);
    localStorage.setItem(KEY_PLAYER, id);
  }
  return id;
}

function now(style) {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  if (style === 'time') return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/* ---------------- 场景与进度 ---------------- */

let BASE_SCENES = [];
let AI_SCENES = [];

function allScenes() {
  return BASE_SCENES.concat(AI_SCENES);
}

function sceneById(id) {
  return allScenes().find((scene) => scene.id === id);
}

function defaultProgress() {
  const scenes = allScenes();
  return { unlocked: scenes.length ? [scenes[0].id] : [], best_scores: {}, total_rounds: 0, last_played: '' };
}

function getProgress() {
  const progress = readStore(KEY_PROGRESS, null);
  if (!progress || typeof progress !== 'object') return defaultProgress();
  progress.unlocked = Array.isArray(progress.unlocked) && progress.unlocked.length ? progress.unlocked : defaultProgress().unlocked;
  progress.best_scores = progress.best_scores || {};
  progress.total_rounds = progress.total_rounds || 0;
  progress.last_played = progress.last_played || '';
  return progress;
}

function saveProgress(progress) {
  writeStore(KEY_PROGRESS, progress);
}

function sceneFull(scene) {
  return scene.turns.reduce((sum, turn) => sum + Math.max(...turn.options.map((option) => option.score)), 0);
}

function sceneBrief(scene, progress) {
  return {
    id: scene.id,
    name: scene.name,
    name_en: scene.name_en,
    icon: scene.icon,
    level: scene.level,
    goal: scene.goal,
    setting: scene.setting,
    npc: scene.npc,
    turns: scene.turns.length,
    best: progress.best_scores[scene.id] || 0,
    full: sceneFull(scene),
    ai: !!scene.ai,
    unlocked: progress.unlocked.includes(scene.id) || !!scene.ai,
  };
}

/* ---------------- 文本相似度（对应 difflib.SequenceMatcher） ---------------- */

function buildIndex(text) {
  const map = new Map();
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (!map.has(ch)) map.set(ch, []);
    map.get(ch).push(i);
  }
  return map;
}

function findLongestMatch(a, alo, ahi, bIndex, blo, bhi) {
  let besti = alo;
  let bestj = blo;
  let bestsize = 0;
  let j2len = new Map();

  for (let i = alo; i < ahi; i += 1) {
    const next = new Map();
    const positions = bIndex.get(a[i]) || [];
    for (const j of positions) {
      if (j < blo) continue;
      if (j >= bhi) break;
      const size = (j2len.get(j - 1) || 0) + 1;
      next.set(j, size);
      if (size > bestsize) {
        besti = i - size + 1;
        bestj = j - size + 1;
        bestsize = size;
      }
    }
    j2len = next;
  }
  return [besti, bestj, bestsize];
}

function matchingBlocks(a, b) {
  const bIndex = buildIndex(b);
  const queue = [[0, a.length, 0, b.length]];
  const blocks = [];
  while (queue.length) {
    const [alo, ahi, blo, bhi] = queue.pop();
    const [i, j, size] = findLongestMatch(a, alo, ahi, bIndex, blo, bhi);
    if (size > 0) {
      blocks.push([i, j, size]);
      if (alo < i && blo < j) queue.push([alo, i, blo, j]);
      if (i + size < ahi && j + size < bhi) queue.push([i + size, ahi, j + size, bhi]);
    }
  }
  blocks.sort((x, y) => x[0] - y[0] || x[1] - y[1]);
  const merged = [];
  blocks.forEach((block) => {
    const last = merged[merged.length - 1];
    if (last && last[0] + last[2] === block[0] && last[1] + last[2] === block[1]) {
      last[2] += block[2];
    } else {
      merged.push(block.slice());
    }
  });
  return merged;
}

function similarity(a, b) {
  const total = a.length + b.length;
  if (!total) return 1;
  const matched = matchingBlocks(a, b).reduce((sum, block) => sum + block[2], 0);
  return (2 * matched) / total;
}

/* ---------------- 语法检查 ---------------- */

function checkGrammar(text) {
  const issues = [];
  RULES.forEach(([pattern, replacement, explain], index) => {
    if (index === RULES.length - 1) return; // 多余空格只自动清理，不算错
    const scanner = new RegExp(pattern.source, 'g');
    let match = scanner.exec(text);
    while (match) {
      const single = new RegExp(pattern.source);
      issues.push({ wrong: match[0], right: match[0].replace(single, replacement), explain });
      if (issues.length >= 3) return;
      match = scanner.exec(text);
    }
  });
  return issues.slice(0, 3);
}

function hasChinese(text) {
  return /[\u4e00-\u9fff]/.test(text);
}

/* ---------------- 判分（对应 game_core.py） ---------------- */

function shuffle(list) {
  const copy = list.slice();
  for (let i = copy.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

function pickOptions(turn, count) {
  const size = Math.max(2, Math.min(count, turn.options.length));
  const ranked = turn.options.slice().sort((x, y) => y.score - x.score).slice(0, size);
  return shuffle(ranked);
}

function judgeChoice(options, index) {
  if (index < 0 || index >= options.length) return null;
  const option = options[index];
  const best = options.reduce((top, item) => (item.score > top.score ? item : top), options[0]);
  return { score: option.score, comment: option.comment, best: best.text, answer: option.text };
}

function judgeTyping(turn, text) {
  const bestOption = turn.options.reduce((top, item) => (item.score > top.score ? item : top), turn.options[0]);
  const reference = bestOption.text;
  const lowered = text.toLowerCase();
  const ratio = similarity(lowered, reference.toLowerCase());
  const hits = turn.keywords.filter((keyword) => lowered.includes(keyword.toLowerCase())).length;

  let base;
  let comment;
  if (ratio >= 0.7) {
    base = SCORE_BEST;
    comment = '表达与参考说法高度接近，可以直接用到真实场景里。';
  } else if (hits >= 2) {
    base = SCORE_GOOD;
    comment = '关键信息都说到了，再打磨一下用词会更地道。';
  } else if (hits === 1 || ratio >= 0.35) {
    base = SCORE_WEAK;
    comment = '部分信息对得上，但表达和场景要求还有距离。';
  } else {
    base = SCORE_BAD;
    comment = '没抓住本轮的关键信息，先看看参考说法再试。';
  }

  const issues = checkGrammar(text);
  const penalty = Math.min(issues.length, 3);
  const score = Math.max(0, base - penalty);
  if (penalty) comment += `（${penalty} 处语法问题，扣 ${penalty} 分）`;

  return { score, comment, best: reference, answer: text, issues };
}

function ratingStars(rate) {
  if (rate >= 0.95) return 5;
  if (rate >= 0.8) return 4;
  if (rate >= 0.65) return 3;
  if (rate >= 0.45) return 2;
  return 1;
}

/* ---------------- 对局引擎（对应 app.py 的路由） ---------------- */

let CURRENT = null;

function buildTurn(session) {
  const scene = sceneById(session.scene_id);
  const turn = scene.turns[session.turn_index];
  const payload = {
    index: session.turn_index + 1,
    total: scene.turns.length,
    npc: turn.npc,
    hint: session.show_hint ? turn.hint : null,
  };
  if (session.mode === 'choice') {
    session.current_options = pickOptions(turn, session.option_count);
    payload.options = session.current_options.map((item) => ({ text: item.text }));
  } else {
    session.current_options = null;
  }
  return payload;
}

function sessionView(session) {
  return {
    session_id: session.id,
    scene_id: session.scene_id,
    scene_name: session.scene_name,
    difficulty: session.difficulty,
    difficulty_name: session.difficulty_name,
    mode: session.mode,
    score: session.score,
    max_score: session.max_score,
    lives: session.lives,
    combo: session.combo,
    best_combo: session.best_combo,
    turn: buildTurn(session),
  };
}

function finishSession(session) {
  const scene = sceneById(session.scene_id);
  const rate = session.max_score ? session.score / session.max_score : 0;
  const progress = getProgress();
  if (session.score > (progress.best_scores[scene.id] || 0)) progress.best_scores[scene.id] = session.score;
  progress.total_rounds += 1;
  progress.last_played = now();

  let unlocked = null;
  if (rate >= PASS_RATE) {
    const ids = allScenes().map((item) => item.id);
    const position = ids.indexOf(scene.id);
    if (position >= 0 && position + 1 < ids.length) {
      const next = allScenes()[position + 1];
      if (!progress.unlocked.includes(next.id)) {
        unlocked = next;
        progress.unlocked.push(next.id);
      }
    }
  }
  saveProgress(progress);

  const entries = readStore(KEY_BOARD, []);
  const board = Array.isArray(entries) ? entries : [];
  board.push({
    scene: scene.name,
    score: session.score,
    max_score: session.max_score,
    rate: Math.round(rate * 1000) / 1000,
    difficulty: session.difficulty_name,
    mode: session.mode === 'typing' ? '自由输入' : '选项',
    time: now(),
  });
  board.sort((x, y) => (y.rate - x.rate) || (y.score - x.score));
  writeStore(KEY_BOARD, board.slice(0, 20));

  return {
    finished: true,
    scene_name: scene.name,
    score: session.score,
    max_score: session.max_score,
    rate: Math.round(rate * 1000) / 1000,
    stars: ratingStars(rate),
    best_combo: session.best_combo,
    passed: rate >= PASS_RATE,
    unlocked: unlocked ? { id: unlocked.id, name: unlocked.name, icon: unlocked.icon } : null,
    best: progress.best_scores[scene.id] || 0,
    records: session.records,
  };
}

function createSession(sceneId, difficulty, mode) {
  const scene = sceneById(sceneId);
  if (!scene) throw new Error('场景不存在');
  const progress = getProgress();
  if (!progress.unlocked.includes(scene.id) && !scene.ai) throw new Error('该场景尚未解锁，先把前一关练到 60%');

  const config = DIFFICULTIES[difficulty] || DIFFICULTIES['2'];
  const session = {
    id: 's-' + Date.now() + '-' + Math.random().toString(16).slice(2, 8),
    scene_id: scene.id,
    scene_name: scene.name,
    difficulty,
    difficulty_name: config.name,
    mode,
    option_count: config.option_count,
    show_hint: config.show_hint,
    lives: config.lives,
    turn_index: 0,
    score: 0,
    max_score: 0,
    combo: 0,
    best_combo: 0,
    records: [],
    current_options: null,
  };
  CURRENT = session;
  const view = sessionView(session);
  view.setting = scene.setting;
  view.goal = scene.goal;
  view.npc = scene.npc;
  return view;
}

function answerSession(sessionId, payload) {
  const session = CURRENT;
  if (!session || session.id !== sessionId) throw new Error('会话已过期，请重新开始一局');

  const scene = sceneById(session.scene_id);
  const turn = scene.turns[session.turn_index];
  let result;

  if (session.mode === 'choice') {
    if (payload.choice_index === undefined || payload.choice_index === null) throw new Error('选项模式需要传 choice_index');
    result = judgeChoice(session.current_options || [], payload.choice_index);
    if (!result) throw new Error('选项下标超出范围');
  } else {
    const text = (payload.text || '').trim();
    if (!text) throw new Error('提交内容不能为空');
    if (hasChinese(text)) throw new Error('这一轮请用英文作答');
    result = judgeTyping(turn, text);
  }

  session.score += result.score;
  session.max_score += Math.max(...turn.options.map((option) => option.score));
  session.records.push({
    turn: session.turn_index + 1,
    npc: turn.npc,
    answer: result.answer,
    score: result.score,
    best: result.best,
  });

  if (result.score >= SCORE_BEST) {
    session.combo += 1;
    session.best_combo = Math.max(session.best_combo, session.combo);
  } else {
    session.combo = 0;
  }
  if (result.score === SCORE_BAD) session.lives -= 1;

  const feedback = {
    score: result.score,
    comment: result.comment,
    best: result.best,
    issues: result.issues || [],
    lives: session.lives,
    combo: session.combo,
  };

  session.turn_index += 1;
  const done = session.turn_index >= scene.turns.length || session.lives <= 0;
  if (done) {
    feedback.result = finishSession(session);
    CURRENT = null;
    return feedback;
  }
  feedback.next = sessionView(session);
  return feedback;
}

/* ---------------- 统一请求层：核心走本地，AI 走后端 ---------------- */

function aiConfig() {
  const cfg = readStore(KEY_AI_CFG, {});
  const legacy = localStorage.getItem(KEY_AI_BASE) || '';
  const endpoint = String(cfg.endpoint || legacy || ARK_ENDPOINT).trim().replace(/\/+$/, '');
  const temperature = parseFloat(cfg.temperature);
  const timeout = parseFloat(cfg.timeout);
  return {
    endpoint,
    kind: /chat\/completions|completions$/i.test(endpoint) ? 'direct' : 'backend',
    model: (cfg.model || DEFAULT_MODEL).trim(),
    temperature: Number.isFinite(temperature) ? Math.min(2, Math.max(0, temperature)) : 0.3,
    timeout: Number.isFinite(timeout) && timeout > 0 ? Math.min(120, timeout) : 30,
    key: cfg.key || '',
  };
}

function aiEnabled() {
  const cfg = aiConfig();
  return cfg.kind === 'direct' ? !!cfg.key : true;
}

/* 直连模式：浏览器直接调 OpenAI 兼容接口，密钥只存在本机，不经过任何服务器 */
async function directChat(messages, options = {}) {
  const cfg = aiConfig();
  if (!cfg.key) throw new Error('还没有填 API 密钥');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), cfg.timeout * 1000);
  let response;
  try {
    response = await fetch(cfg.endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${cfg.key}` },
      body: JSON.stringify({
        model: cfg.model,
        messages,
        temperature: options.temperature === undefined ? cfg.temperature : options.temperature,
        max_tokens: options.maxTokens || 500,
      }),
      signal: controller.signal,
    });
  } catch (error) {
    if (error && error.name === 'AbortError') throw new Error(`请求超过 ${cfg.timeout} 秒没有返回，可以调大超时再试`);
    throw new Error('连不上接口：网络不通，或浏览器被跨域（CORS）拦住了');
  } finally {
    clearTimeout(timer);
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = (data && data.error && data.error.message) || (data && data.message) || `接口返回 ${response.status}`;
    throw new Error(`模型调用失败：${String(detail).slice(0, 160)}`);
  }
  const text = data && data.choices && data.choices[0] && data.choices[0].message && data.choices[0].message.content;
  if (!text || !String(text).trim()) throw new Error('模型返回了空内容，换个模型或换个问法再试');
  return String(text).trim();
}

const SCENE_PROMPT = '你是英语口语教材编写者。只输出一个 JSON 对象，不要任何解释文字。结构：'
  + '{"id":"英文小写标识","name":"中文场景名","name_en":"英文场景名","icon":"一个 emoji",'
  + '"level":难度整数,"setting":"中文情境描述","goal":"中文练习目标","npc":"NPC 英文身份",'
  + '"turns":[{"npc":"NPC 英文台词","hint":"中文提示","keywords":["关键词1","关键词2"],'
  + '"options":[{"text":"英文回应","score":10,"comment":"中文点评"},{"text":"...","score":7,"comment":"..."},'
  + '{"text":"...","score":3,"comment":"..."},{"text":"...","score":0,"comment":"..."}]}]}。'
  + '要求：3 轮对话；每轮 4 个选项；分值只能是 10、7、3、0 且各一条；'
  + 'keywords 是回答里应该出现的关键词，2 到 3 个；comment 用中文，一句话。';

const SCENE_KEYS = ['id', 'name', 'name_en', 'icon', 'level', 'setting', 'goal', 'npc', 'turns'];
const TURN_KEYS = ['npc', 'hint', 'keywords', 'options'];
const OPTION_KEYS = ['text', 'score', 'comment'];

function validScene(scene) {
  if (!scene || typeof scene !== 'object') return false;
  if (SCENE_KEYS.some((key) => !(key in scene))) return false;
  if (!Array.isArray(scene.turns) || !scene.turns.length) return false;
  return scene.turns.every((turn) => {
    if (!turn || typeof turn !== 'object') return false;
    if (TURN_KEYS.some((key) => !(key in turn))) return false;
    const options = turn.options;
    if (!Array.isArray(options) || options.length < 2) return false;
    return options.every((option) => option && typeof option === 'object' && OPTION_KEYS.every((key) => key in option));
  });
}

/* 与 ai_client.normalize_scene 一致：分值按相对高低重排成 10/7/3/0 */
function normalizeScene(scene, theme, level) {
  if (!scene || typeof scene !== 'object') throw new Error('生成的不是 JSON 对象');
  scene.name = scene.name || (theme ? `AI 场景：${theme}` : 'AI 生成场景');
  scene.name_en = scene.name_en || 'AI Generated Scene';
  scene.icon = scene.icon || '🤖';
  scene.level = Number(scene.level) || level || 2;
  scene.setting = scene.setting || '由大模型生成的练习场景';
  scene.goal = scene.goal || '自由练习';
  scene.npc = scene.npc || 'Partner';
  scene.turns = Array.isArray(scene.turns) ? scene.turns : [];

  scene.turns.forEach((turn) => {
    if (!turn || typeof turn !== 'object') return;
    turn.npc = turn.npc || 'Hello!';
    turn.hint = turn.hint || '按场景自然回应即可';
    turn.keywords = Array.isArray(turn.keywords) ? turn.keywords : [];
    const options = (Array.isArray(turn.options) ? turn.options : []).filter((item) => item && typeof item === 'object');
    options.forEach((option, index) => {
      option.text = option.text || `Option ${index + 1}`;
      option.comment = option.comment || '按场景语境判断。';
      const score = parseInt(option.score, 10);
      option.score = Number.isFinite(score) ? score : 0;
    });
    options.sort((a, b) => b.score - a.score);
    options.forEach((option, index) => {
      option.score = [10, 7, 3, 0][index] === undefined ? 0 : [10, 7, 3, 0][index];
    });
    turn.options = options;
  });
  return scene;
}

async function directReview(body) {
  const scene = sceneById(body.scene_id);
  const system = '你是中国大学英语口语课的助教。用中文点评学生的英文回答，80 字以内，'
    + '先表扬一个具体优点，再给一条可执行的改进建议，最后给一句更地道的表达。不要用 Markdown，不要换行。';
  const user = `场景：${scene ? scene.name : '英语对话'}\n对方说：${body.npc_line}\n学生回答：${body.answer}\n参考说法：${body.reference || ''}`;
  return { review: await directChat([{ role: 'system', content: system }, { role: 'user', content: user }]) };
}

async function directRoleplay(body) {
  const scene = sceneById(body.scene_id);
  if (!scene) throw new Error('场景不存在');
  const system = `You are ${scene.npc} in this situation: ${scene.setting}. `
    + 'The user is practising spoken English. Reply in English, at most two sentences, '
    + `stay in character, and end with a short question. Scene goal: ${scene.goal}`;
  const history = (body.messages || []).slice(-10)
    .filter((item) => item && (item.role === 'user' || item.role === 'assistant'))
    .map((item) => ({ role: item.role, content: String(item.content || '').slice(0, 500) }));
  const messages = [{ role: 'system', content: system }].concat(history);
  return { reply: await directChat(messages, { temperature: 0.8, maxTokens: 220 }) };
}

async function directScene(body) {
  const theme = String(body.theme || '').trim();
  const level = body.level || 2;
  let text = await directChat(
    [{ role: 'system', content: SCENE_PROMPT }, { role: 'user', content: `主题：${theme}；难度：${level}（1 简单 3 较难）` }],
    { temperature: 0.9, maxTokens: 1600 },
  );
  text = text.trim();
  if (text.startsWith('```')) text = text.replace(/^```(?:json)?/i, '').replace(/```$/, '').trim();
  const start = text.indexOf('{');
  const end = text.lastIndexOf('}');
  if (start < 0 || end < 0) throw new Error('模型没有返回 JSON');
  let scene;
  try {
    scene = JSON.parse(text.slice(start, end + 1));
  } catch (error) {
    throw new Error(`JSON 解析失败：${error.message}`);
  }
  scene = normalizeScene(scene, theme, level);
  if (!validScene(scene)) throw new Error('生成的场景缺少必要字段');

  const base = String(scene.id || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'ai-scene';
  const used = new Set(allScenes().map((item) => item.id));
  let sceneId = base;
  let suffix = 2;
  while (used.has(sceneId)) {
    sceneId = `${base}-${suffix}`;
    suffix += 1;
  }
  scene.id = sceneId;
  scene.ai = true;
  scene.theme = theme;
  return { scene: sceneBrief(scene, getProgress()), detail: scene };
}

async function aiApi(path, body) {
  const cfg = aiConfig();
  if (cfg.kind === 'backend') {
    let response;
    try {
      response = await fetch(cfg.endpoint + path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Player-Id': playerId() },
        body: JSON.stringify(body),
      });
    } catch (error) {
      throw new Error('连不上后端，检查地址和网络（跨域需要后端开启 CORS）');
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = typeof data.detail === 'string' ? data.detail : `后端返回 ${response.status}`;
      throw new Error(detail);
    }
    return data;
  }

  if (!cfg.key) throw new Error('还没有填 API 密钥，去「我的 → AI 接入设置」里填一下');
  if (path === '/api/ai/review') return directReview(body);
  if (path === '/api/ai/roleplay') return directRoleplay(body);
  if (path === '/api/ai/scene') return directScene(body);
  throw new Error('接口不存在');
}

async function api(path, options = {}) {
  const body = options.body ? JSON.parse(options.body) : {};
  if (path.startsWith('/api/ai/')) return aiApi(path, body);

  switch (path) {
    case '/api/meta':
      return {
        version: '3.1.0',
        scene_count: allScenes().length,
        turn_count: allScenes().reduce((sum, scene) => sum + scene.turns.length, 0),
        ai_enabled: aiEnabled(),
        difficulties: Object.keys(DIFFICULTIES).map((key) => ({ key, ...DIFFICULTIES[key] })),
        pass_rate: PASS_RATE,
      };
    case '/api/scenes': {
      const progress = getProgress();
      return { scenes: allScenes().map((scene) => sceneBrief(scene, progress)) };
    }
    case '/api/session':
      return createSession(body.scene_id, body.difficulty || '2', body.mode || 'choice');
    case '/api/answer':
      return answerSession(body.session_id, body);
    case '/api/progress': {
      const progress = getProgress();
      return {
        unlocked: progress.unlocked,
        best_scores: progress.best_scores,
        total_rounds: progress.total_rounds,
        last_played: progress.last_played,
        total_best: Object.values(progress.best_scores).reduce((sum, value) => sum + value, 0),
      };
    }
    case '/api/leaderboard':
      return { entries: readStore(KEY_BOARD, []) };
    default:
      throw new Error('接口不存在');
  }
}

let toastTimer = null;
function toast(message) {
  const node = $('toast');
  node.textContent = message;
  node.classList.remove('hidden');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.add('hidden'), 2400);
}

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
    `<div><b>${state.meta.ai_enabled ? '已配' : '纯离线'}</b>AI</div>`,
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
          <span>${'★'.repeat(scene.level)}${'☆'.repeat(Math.max(0, 3 - scene.level))}</span>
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
  fillAiFields();
}

function refreshSideViews() {
  loadScenes().catch(() => {});
  loadMe().catch(() => {});
}

/* ---------------- AI 增强 ---------------- */

function aiOffHint() {
  return '还没开启 AI：去「我的 → AI 接入设置」填接口地址和密钥，离线练习不受影响';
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
    // 后端回传完整场景，顺手存进本机，下次打开还在
    const detail = data.detail || data.scene;
    const saved = readStore(KEY_AI_SCENES, []);
    const list = Array.isArray(saved) ? saved : [];
    if (detail && Array.isArray(detail.turns) && !list.some((item) => item.id === detail.id)) {
      list.push({ ...detail, ai: true });
      writeStore(KEY_AI_SCENES, list);
    }
    await loadAiScenes();
    toast(`已生成「${data.scene.name}」，${data.scene.turns} 轮，可以直接开练`);
    await loadScenes();
  } catch (error) {
    toast(error.message);
  } finally {
    button.disabled = false;
    button.textContent = '生成';
  }
}

/* ---------------- 启动 ---------------- */

async function loadAiScenes() {
  const saved = readStore(KEY_AI_SCENES, []);
  AI_SCENES = (Array.isArray(saved) ? saved : []).filter((scene) => scene && scene.id && Array.isArray(scene.turns) && scene.turns.length);
  AI_SCENES.forEach((scene) => {
    scene.ai = true;
    scene.icon = scene.icon || '🤖';
    scene.level = scene.level || 2;
  });
}

async function loadBaseScenes() {
  const response = await fetch('scenes.json', { cache: 'no-cache' });
  if (!response.ok) throw new Error('题库加载失败');
  const data = await response.json();
  BASE_SCENES = (data.scenes || []).slice();
}

function fillAiFields() {
  const cfg = aiConfig();
  $('cfg-model').value = cfg.model;
  $('cfg-temp').value = cfg.temperature;
  $('cfg-timeout').value = cfg.timeout;
  $('cfg-endpoint').value = cfg.endpoint;
  $('cfg-key').value = '';
  $('cfg-key').placeholder = cfg.key ? '已保存，留空则不修改' : 'ark-...';
  updateAiState();
}

function updateAiState() {
  const cfg = aiConfig();
  const node = $('ai-state');
  node.classList.remove('ok', 'err');
  if (cfg.kind === 'backend') {
    node.textContent = `走后端：${cfg.endpoint}，密钥由服务端保存，AI 三个功能已开启。`;
    node.classList.add('ok');
  } else if (cfg.key) {
    node.textContent = `接入设置已保存在本机浏览器：直连 ${cfg.model}，温度 ${cfg.temperature}，超时 ${cfg.timeout} 秒。`;
    node.classList.add('ok');
  } else {
    node.textContent = '接口地址是直连模式，但还没填 API 密钥，现在是纯离线模式；判分、解锁、排行榜都不受影响。';
  }
}

function bindAiSettings() {
  $('btn-save-ai').onclick = () => {
    const endpoint = ($('cfg-endpoint').value.trim() || ARK_ENDPOINT).replace(/\/+$/, '');
    if (!/^https?:\/\//i.test(endpoint)) {
      toast('接口地址要以 http:// 或 https:// 开头');
      return;
    }
    const model = $('cfg-model').value.trim() || DEFAULT_MODEL;
    const tempValue = parseFloat($('cfg-temp').value);
    const temperature = Number.isFinite(tempValue) ? Math.min(2, Math.max(0, tempValue)) : 0.3;
    const timeoutValue = parseFloat($('cfg-timeout').value);
    const timeout = Number.isFinite(timeoutValue) && timeoutValue > 0 ? Math.min(120, timeoutValue) : 30;
    const typed = $('cfg-key').value.trim();
    const previous = readStore(KEY_AI_CFG, {});
    const key = typed || previous.key || '';

    writeStore(KEY_AI_CFG, { endpoint, model, temperature, timeout, key });
    localStorage.removeItem(KEY_AI_BASE);
    $('cfg-key').value = '';
    fillAiFields();
    toast('接入设置已保存到本机浏览器');
    loadMeta().catch(() => {});
  };
}

async function bindEvents() {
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

  bindAiSettings();
}

(async function init() {
  try {
    await loadBaseScenes();
    await loadAiScenes();
    await bindEvents();
    await loadMeta();
    await loadScenes();
    playerId();
  } catch (error) {
    $('scene-list').innerHTML = `<div class="about">加载失败：${error.message}</div>`;
  }
})();