// Costanti di gioco
const TILE_SIZE = 20;

// URL WebSocket dinamico: funziona sia in locale sia raggiunto dalla LAN in aula,
// e passa a wss:// automaticamente se la pagina è servita su HTTPS.
const WS_URL = (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws';

// Programmi di default
const PROGRAM_A = `# Giocatore A (Pattugliatore)
turn sudest
move 5
fire
repeat 20
    move rnd
    turn rnd
    fire
endrepeat`;

const PROGRAM_B = `# Giocatore B (Difensore)
move 3
turn nordovest
fire
repeat 20
    move 2
    turn rnd
    fire
endrepeat`;

// Statistiche (persistite in localStorage)
const STATS_KEY = 'lbeing-stats';
let totalGames = 0;
let totalWinsA = 0;
let totalWinsB = 0;

// App State
let app;
let ws;
let isConnected = false;
let gameState = null;
let editorA, editorB; // CodeMirror instances
let tanksLayer, bulletsLayer, wallsLayer; // livelli PixiJS persistenti
const bulletPool = [];       // object pooling dei Graphics dei proiettili
let tankSpriteA = null, tankSpriteB = null; // sprite persistenti dei tank
let lastWallsKey = null;     // P3: cache dei muri (JSON del layout) per non ridisegnare ogni tick

// DOM Elements
const connectBtn = document.getElementById('btn-connect');
const nextBtn = document.getElementById('btn-next');
const autoBtn = document.getElementById('btn-auto');
const stopBtn = document.getElementById('btn-stop');
const resetBtn = document.getElementById('btn-reset');
const statusSpan = document.getElementById('connection-status');
const turnCounter = document.getElementById('turn-counter');
const statusA = document.getElementById('status-a');
const statusB = document.getElementById('status-b');
const scoreA = document.getElementById('score-a');
const scoreB = document.getElementById('score-b');
const winsA = document.getElementById('wins-a');
const winsB = document.getElementById('wins-b');
const winrateA = document.getElementById('winrate-a');
const winrateB = document.getElementById('winrate-b');
const gameMessage = document.getElementById('end-game-message');
const errorA = document.getElementById('error-a');
const errorB = document.getElementById('error-b');
const hpTextA = document.getElementById('hp-text-a');
const hpTextB = document.getElementById('hp-text-b');
const battleLog = document.getElementById('battle-log');
const replayBtn = document.getElementById('btn-replay');

let currentTurn = 0;
let isRunning = false; // True se la simulazione è in esecuzione

// --- Statistiche persistite ---------------------------------------------------

function loadStats() {
    try {
        const saved = JSON.parse(localStorage.getItem(STATS_KEY)) || {};
        totalGames = saved.totalGames || 0;
        totalWinsA = saved.totalWinsA || 0;
        totalWinsB = saved.totalWinsB || 0;
    } catch (e) {
        // localStorage non disponibile o corrotto: si riparte da zero
    }
    renderStats();
}

function saveStats() {
    try {
        localStorage.setItem(STATS_KEY, JSON.stringify({
            totalGames, totalWinsA, totalWinsB
        }));
    } catch (e) {
        // localStorage pieno o disabilitato: le statistiche restano solo in memoria
    }
}

function renderStats() {
    winsA.textContent = totalWinsA;
    winsB.textContent = totalWinsB;
    const pctA = totalGames > 0 ? ((totalWinsA / totalGames) * 100).toFixed(1) : '0.0';
    const pctB = totalGames > 0 ? ((totalWinsB / totalGames) * 100).toFixed(1) : '0.0';
    winrateA.textContent = pctA + '%';
    winrateB.textContent = pctB + '%';
}

// --- Editor CodeMirror --------------------------------------------------------

function initEditors() {
    const sharedOptions = {
        mode: 'lbeing',          // mode personalizzata definita in lbeing-mode.js
        theme: 'monokai',
        lineNumbers: true,
        lineWrapping: true,
        readOnly: false
    };

    editorA = CodeMirror.fromTextArea(document.getElementById('code-a'), sharedOptions);
    editorA.setValue(PROGRAM_A);

    editorB = CodeMirror.fromTextArea(document.getElementById('code-b'), sharedOptions);
    editorB.setValue(PROGRAM_B);

    // Validazione on-the-fly con debounce (400 ms dall'ultima modifica)
    editorA.on('change', () => scheduleValidate('A'));
    editorB.on('change', () => scheduleValidate('B'));
}

// --- Validazione on-the-fly via /validate ---------------------------------------

const validateTimers = { A: null, B: null };
const errorLineMarkers = { A: null, B: null };

function scheduleValidate(player) {
    clearTimeout(validateTimers[player]);
    validateTimers[player] = setTimeout(() => validateCode(player), 400);
}

function validateCode(player) {
    const editor = (player === 'A') ? editorA : editorB;
    fetch('/validate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: editor.getValue() })
    })
        .then(response => response.json())
        .then(result => renderValidation(player, result))
        .catch(() => {
            // Backend non raggiungibile: non disturbiamo lo studente con errori di rete
        });
}

function renderValidation(player, result) {
    const editor = (player === 'A') ? editorA : editorB;
    const panel = (player === 'A') ? errorA : errorB;

    // Rimuove l'evidenziazione della riga con errore, se presente
    if (errorLineMarkers[player] !== null) {
        editor.removeLineClass(errorLineMarkers[player], 'background', 'lbeing-error-line');
        errorLineMarkers[player] = null;
    }

    if (result.valid) {
        panel.textContent = '';
        panel.classList.add('hidden');
        return;
    }

    let text = result.error || 'Errore di sintassi.';
    if (result.line) {
        text += result.column ? ` (riga ${result.line}, colonna ${result.column})` : ` (riga ${result.line})`;
        // Evidenzia la riga nel codice
        const line = Math.max(0, result.line - 1);
        editor.addLineClass(line, 'background', 'lbeing-error-line');
        errorLineMarkers[player] = line;
    }
    panel.textContent = text;
    panel.classList.remove('hidden');
}

// --- P2: Theater mode — evidenziazione della riga in esecuzione --------------------------

// Indice dell'ultima riga evidenziata per player (null = nessuna).
// Si aggiorna solo al cambiare riga: niente addLineClass/removeLineClass inutili a 20 FPS.
const execLineMarkers = { A: null, B: null };

function setExecLine(player, line) {
    const editor = (player === 'A') ? editorA : editorB;
    const prev = execLineMarkers[player];
    if (prev !== null) {
        editor.removeLineClass(prev, 'background', 'lbeing-exec-line');
        execLineMarkers[player] = null;
    }
    if (line !== null && line !== undefined) {
        const idx = Math.max(0, line - 1); // Token.line è 1-based, CodeMirror 0-based
        editor.addLineClass(idx, 'background', 'lbeing-exec-line');
        execLineMarkers[player] = idx;
    }
}

function highlightExecLines(lines) {
    if (!lines) return;
    setExecLine('A', lines.A);
    setExecLine('B', lines.B);
}

function clearExecLines() {
    setExecLine('A', null);
    setExecLine('B', null);
}

// --- P1: Replay JSON — richiesta e download della partita registrata --------------------

function requestReplay() {
    if (!isConnected || !ws) {
        alert('Non connesso al server.');
        return;
    }
    ws.send(JSON.stringify({ action: 'replay' }));
}

function downloadReplay(data) {
    const ticks = data.ticks || [];
    if (ticks.length === 0) {
        alert('Nessun tick registrato: avvia prima una partita.');
        return;
    }
    const payload = {
        timestamp: new Date().toISOString(),
        dropped_ticks: data.dropped || 0,
        code_a: data.code_a,
        code_b: data.code_b,
        ticks: ticks
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `replay_lbeing_${Date.now()}.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    battleLog.textContent = `Replay scaricato: ${ticks.length} tick`;
}

// --- Lock/Unlock Editor ------------------------------------------------------------

function lockEditors() {
    editorA.setOption('readOnly', true);
    editorB.setOption('readOnly', true);
    document.getElementById('file-a').disabled = true;
    document.getElementById('file-b').disabled = true;
    document.getElementById('save-a').disabled = true;
    document.getElementById('save-b').disabled = true;
    document.querySelectorAll('.example-btn').forEach(btn => { btn.disabled = true; });
    document.querySelector('label[for="file-a"]').style.opacity = '0.5';
    document.querySelector('label[for="file-b"]').style.opacity = '0.5';
}

function unlockEditors() {
    editorA.setOption('readOnly', false);
    editorB.setOption('readOnly', false);
    document.getElementById('file-a').disabled = false;
    document.getElementById('file-b').disabled = false;
    document.getElementById('save-a').disabled = false;
    document.getElementById('save-b').disabled = false;
    document.querySelectorAll('.example-btn').forEach(btn => { btn.disabled = false; });
    document.querySelector('label[for="file-a"]').style.opacity = '1';
    document.querySelector('label[for="file-b"]').style.opacity = '1';
}

// --- Upload/Download file .lbng -------------------------------------------------------

function setupFileUploads() {
    document.getElementById('file-a').addEventListener('change', (e) => {
        loadFile(e.target.files[0], editorA);
        e.target.value = ''; // permette di ricaricare lo stesso file
    });

    document.getElementById('file-b').addEventListener('change', (e) => {
        loadFile(e.target.files[0], editorB);
        e.target.value = '';
    });
}

function loadFile(file, editor) {
    if (!file) return;

    if (!file.name.endsWith('.lbng')) {
        alert('Seleziona un file .lbng');
        return;
    }

    const reader = new FileReader();
    reader.onload = (e) => {
        editor.setValue(e.target.result);
    };
    reader.readAsText(file);
}

function saveFile(editor, playerName) {
    const filename = prompt(`Inserisci il nome del file per il Giocatore ${playerName}:`, `giocatore_${playerName.toLowerCase()}.lbng`);
    if (!filename) return;

    const content = editor.getValue();
    const blob = new Blob([content], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename.endsWith('.lbng') ? filename : filename + '.lbng';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

function setupSaveButtons() {
    document.getElementById('save-a').addEventListener('click', () => {
        saveFile(editorA, 'A');
    });

    document.getElementById('save-b').addEventListener('click', () => {
        saveFile(editorB, 'B');
    });
}

// --- Esempi preconfezionati -------------------------------------------------------------

function setupExampleButtons() {
    document.querySelectorAll('.example-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const name = btn.dataset.example;
            const editor = (btn.dataset.player === 'A') ? editorA : editorB;
            fetch('/static/examples/' + encodeURIComponent(name) + '.lbng')
                .then(response => {
                    if (!response.ok) throw new Error('file non trovato');
                    return response.text();
                })
                .then(text => {
                    editor.setValue(text);
                })
                .catch(() => {
                    alert('Impossibile caricare l\'esempio "' + name + '".');
                });
        });
    });
}

// --- Inizializzazione PixiJS ----------------------------------------------------------------

async function initPixi() {
    const container = document.getElementById('game-canvas-container');

    app = new PIXI.Application();
    await app.init({
        background: '#101010',
        width: 800,
        height: 400,
        antialias: true
    });

    container.appendChild(app.canvas);

    // Livelli: griglia (statica), muri (statici tra i round), tank (2 sprite persistenti), proiettili (pool)
    app.stage.grid = new PIXI.Container();
    app.stage.addChild(app.stage.grid);

    wallsLayer = new PIXI.Container();
    app.stage.addChild(wallsLayer);

    tanksLayer = new PIXI.Container();
    app.stage.addChild(tanksLayer);

    bulletsLayer = new PIXI.Container();
    app.stage.addChild(bulletsLayer);
}

// --- Disegno griglia ------------------------------------------------------------------------

function drawGrid(cols, rows) {
    app.stage.grid.removeChildren();

    const graphics = new PIXI.Graphics();
    graphics.strokeStyle = { width: 1, color: 0x333333 };

    for (let x = 0; x <= cols; x++) {
        graphics.moveTo(x * TILE_SIZE, 0);
        graphics.lineTo(x * TILE_SIZE, rows * TILE_SIZE);
    }

    for (let y = 0; y <= rows; y++) {
        graphics.moveTo(0, y * TILE_SIZE);
        graphics.lineTo(cols * TILE_SIZE, y * TILE_SIZE);
    }

    graphics.stroke();
    app.stage.grid.addChild(graphics);

    // Centra la griglia nella visuale
    const gridWidth = cols * TILE_SIZE;
    const gridHeight = rows * TILE_SIZE;

    app.stage.grid.x = (app.screen.width - gridWidth) / 2;
    app.stage.grid.y = (app.screen.height - gridHeight) / 2;
    wallsLayer.x = app.stage.grid.x;
    wallsLayer.y = app.stage.grid.y;
    tanksLayer.x = app.stage.grid.x;
    tanksLayer.y = app.stage.grid.y;
    bulletsLayer.x = app.stage.grid.x;
    bulletsLayer.y = app.stage.grid.y;
}

// --- Muri / ostacoli -----------------------------------------------------------------------------

function drawWalls(walls) {
    // P3: i muri sono stabili tra i round e tra i tick della stessa partita:
    // la cache su JSON del layout evita di ridisegnarli a ogni aggiornamento.
    const key = JSON.stringify(walls || []);
    if (key === lastWallsKey) return;
    lastWallsKey = key;

    wallsLayer.removeChildren();
    if (!walls || walls.length === 0) return;

    const graphics = new PIXI.Graphics();
    graphics.beginFill(0x795548); // marrone: distinto da tank (rosa/azzurro) e proiettili (giallo/verde)
    for (const [row, col] of walls) {
        // Backend: x = riga, y = colonna -> PixiJS: y = verticale (riga), x = orizzontale (colonna)
        graphics.drawRect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE);
    }
    graphics.endFill();
    wallsLayer.addChild(graphics);
}

// --- Errori di sintassi/runtime nei pannelli player ----------------------------------------------

function showPlayerError(player, message, line, column) {
    const panel = (player === 'A') ? errorA : errorB;
    let text = message || 'Errore nel programma.';
    if (line) {
        text += column ? ` (riga ${line}, colonna ${column})` : ` (riga ${line})`;
    }
    panel.textContent = text;
    panel.classList.remove('hidden');
}

function clearPlayerErrors() {
    errorA.textContent = '';
    errorA.classList.add('hidden');
    errorB.textContent = '';
    errorB.classList.add('hidden');
}

// --- Barra HP ------------------------------------------------------------------------------------------------

function updateHP(player, hp, maxHp) {
    const fillEl = document.getElementById(`hp-${player.toLowerCase()}`).querySelector('.hp-fill');
    const textEl = (player === 'A') ? hpTextA : hpTextB;
    const ratio = maxHp > 0 ? Math.max(0, hp) / maxHp : 0;
    fillEl.style.width = (ratio * 100) + '%';
    fillEl.classList.remove('hp-medium', 'hp-low');
    if (ratio <= 0.34) fillEl.classList.add('hp-low');
    else if (ratio <= 0.67) fillEl.classList.add('hp-medium');
    textEl.textContent = `${hp}/${maxHp}`;
}

// --- Log eventi di battaglia (ultimi 3) ----------------------------------------------------------------------------------

function logBattleEvents(events) {
    if (!events || events.length === 0) {
        battleLog.textContent = 'Pronto';
        return;
    }
    const parts = [];
    for (const ev of events) {
        if (ev.type === 'hit') parts.push(`Colpo a ${ev.target} (HP ${ev.hp})`);
        else if (ev.type === 'destroyed') parts.push(`${ev.target} distrutto!`);
        else if (ev.type === 'bullet_clash') parts.push('Proiettili annullati!');
        else if (ev.type === 'crash') parts.push('Urto tra tank!');
        else if (ev.type === 'fire') parts.push(`Sparo di ${ev.source}`);
    }
    battleLog.textContent = parts.slice(-3).join(' · ');
}

// --- Rendering dello stato di gioco --------------------------------------------------------------------------

function drawState(state) {
    // P3: Muri (disegnati sotto i tank; il layer è sotto tanksLayer nell'albero Pixi)
    drawWalls(state.walls);

    // Tank: due sprite persistenti, aggiornati in-place (nessuna ricreazione ogni tick)
    drawLBeing(tankSpriteA, state.lbeingA, 0xFF4081); // Rosa
    drawLBeing(tankSpriteB, state.lbeingB, 0x40C4FF); // Azzurro

    // Proiettili: object pooling — si riusano i Graphics invece di ricrearli
    renderBullets(state.bullets || []);

    // Statistiche UI
    statusA.textContent = state.lbeingA.alive ? 'Vivo' : 'Distrutto';
    statusB.textContent = state.lbeingB.alive ? 'Vivo' : 'Distrutto';
    scoreA.textContent = state.lbeingA.score;
    scoreB.textContent = state.lbeingB.score;
    updateHP('A', state.lbeingA.hp, state.lbeingA.maxHp);
    updateHP('B', state.lbeingB.hp, state.lbeingB.maxHp);
    logBattleEvents(state.events);

    // Contatore di turni
    currentTurn++;
    turnCounter.textContent = `Turno: ${currentTurn}`;
}

// Disegna un tank come freccia orientata nella sua direzione.
// Convention backend: x = riga (verticale), y = colonna (orizzontale);
// direction = [delta_riga, delta_col]. In PixiJS y cresce verso il basso,
// quindi l'angolo di rotazione è atan2(delta_riga, delta_col): la forma è
// disegnata centrata nell'origine puntando a destra (rotazione 0 = est).
function drawLBeing(sprite, lbeing, color) {
    if (!sprite) return;

    const displayColor = lbeing.alive ? color : 0x555555;
    sprite.alpha = lbeing.alive ? 1.0 : 0.5;

    const dir = lbeing.direction || [0, 1];
    const angle = Math.atan2(dir[0], dir[1]); // 0 = est, π/2 = sud, ±π = ovest, -π/2 = nord

    sprite.clear();
    // Freccia centrata nell'origine, punta verso est (+x)
    sprite.poly([
        -TILE_SIZE / 2 + 2, -TILE_SIZE / 2 + 2,
        -TILE_SIZE / 2 + 2, TILE_SIZE / 2 - 2,
        TILE_SIZE / 2 - 2, 0
    ]);
    sprite.fill({ color: displayColor });

    // Il centro della sprite coincide con il centro della tessella
    sprite.x = lbeing.y * TILE_SIZE + TILE_SIZE / 2;  // colonna → orizzontale
    sprite.y = lbeing.x * TILE_SIZE + TILE_SIZE / 2;  // riga → verticale
    sprite.rotation = angle;
}

// Object pooling dei proiettili: riusa i Graphics invece di ricrearli a ogni tick.
function renderBullets(bullets) {
    for (let i = 0; i < bullets.length; i++) {
        let g = bulletPool[i];
        if (!g) {
            g = new PIXI.Graphics();
            bulletPool.push(g);
            bulletsLayer.addChild(g);
        }
        g.visible = true;
        g.clear();

        // Giocatore A ('), giallo; Giocatore B (°), verde
        const bulletColor = (bullets[i].shape === "'") ? 0xFFFF00 : 0x00FF00;
        const cx = bullets[i].y * TILE_SIZE + TILE_SIZE / 2; // colonna → orizzontale
        const cy = bullets[i].x * TILE_SIZE + TILE_SIZE / 2; // riga → verticale
        g.circle(cx, cy, 3);
        g.fill({ color: bulletColor });
    }
    // Nasconde i Graphics in eccesso (non ricreati, solo nascosti)
    for (let i = bullets.length; i < bulletPool.length; i++) {
        bulletPool[i].visible = false;
    }
}

// --- Avvio partita ----------------------------------------------------------------------------------

// Invia il codice dei due editor al backend, avviando una nuova partita.
// Pulisce i pannelli errori: eventuali errori verranno inviati di nuovo dal backend.
function sendStart() {
    clearPlayerErrors();
    battleLog.textContent = 'Pronto';
    ws.send(JSON.stringify({
        action: 'start',
        code_a: editorA.getValue(),
        code_b: editorB.getValue()
    }));
}

// --- Connessione WebSocket ----------------------------------------------------------------------------------

function connect() {
    ws = new WebSocket(WS_URL);

    ws.onopen = () => {
        isConnected = true;
        currentTurn = 0;
        turnCounter.textContent = 'Turno: 0';
        gameMessage.classList.add('hidden');
        statusSpan.textContent = 'Connesso';
        statusSpan.className = 'status connected';
        enableControls();
        connectBtn.style.display = 'none';

        // Invia il codice degli editor e si ferma subito (partenza manuale)
        sendStart();
        ws.send(JSON.stringify({ action: 'stop' }));
    };

    ws.onclose = () => {
        isConnected = false;
        statusSpan.textContent = 'Disconnesso';
        statusSpan.className = 'status disconnected';
        disableControls();
        clearExecLines();
        connectBtn.style.display = 'block';
    };

    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);

        if (data.type === 'update') {
            gameState = data.state;
            if (app.stage.grid.children.length === 0) {
                drawGrid(data.state.cols, data.state.rows);
                ensureTankSprites();
            }
            drawState(data.state);
            highlightExecLines(data.lines); // P2: theater mode — riga in esecuzione
        } else if (data.type === 'replay') {
            downloadReplay(data);           // P1: replay JSON
        } else if (data.type === 'error') {
            showPlayerError(data.player, data.message, data.line, data.column);
        } else if (data.type === 'end_stage') {
            gameState = data.state;
            drawState(data.state);

            // Ferma l'auto-play e sblocca gli editor
            isRunning = false;
            unlockEditors();
            ws.send(JSON.stringify({ action: 'stop' }));

            // Traccia le vittorie e aggiorna le percentuali (persistite in localStorage)
            totalGames++;
            let message = 'Fine dello stage! ';
            if (!data.state.lbeingA.alive && !data.state.lbeingB.alive) {
                message += 'Tutti e due i tank distrutti: pareggio!';
            } else if (!data.state.lbeingA.alive) {
                message += 'Vittoria del Giocatore B!';
                totalWinsB++;
            } else if (!data.state.lbeingB.alive) {
                message += 'Vittoria del Giocatore A!';
                totalWinsA++;
            }
            saveStats();
            renderStats();

            gameMessage.textContent = message;
            gameMessage.classList.remove('hidden');
        }
    };
}

// Crea (una sola volta) le due sprite persistenti dei tank
function ensureTankSprites() {
    if (!tankSpriteA) {
        tankSpriteA = new PIXI.Graphics();
        tanksLayer.addChild(tankSpriteA);
    }
    if (!tankSpriteB) {
        tankSpriteB = new PIXI.Graphics();
        tanksLayer.addChild(tankSpriteB);
    }
}

// --- Controlli -----------------------------------------------------------------------------------

function enableControls() {
    nextBtn.disabled = false;
    autoBtn.disabled = false;
    stopBtn.disabled = false;
    resetBtn.disabled = false;
    replayBtn.disabled = false;

    nextBtn.onclick = () => {
        gameMessage.classList.add('hidden');
        if (!isRunning) {
            // Primo passo: invia il codice al backend e azzera il contatore di turni
            currentTurn = 0;
            turnCounter.textContent = 'Turno: 0';
            isRunning = true;
            lockEditors();
            sendStart();
            // Si ferma subito per evitare l'auto-esecuzione
            ws.send(JSON.stringify({ action: 'stop' }));
        }
        ws.send(JSON.stringify({ action: 'step' }));
    };

    autoBtn.onclick = () => {
        gameMessage.classList.add('hidden');
        // Nuovo game: azzera il contatore di turni
        currentTurn = 0;
        turnCounter.textContent = 'Turno: 0';
        isRunning = true;
        lockEditors();
        sendStart();
    };

    stopBtn.onclick = () => {
        isRunning = false;
        unlockEditors();
        ws.send(JSON.stringify({ action: 'stop' }));
    };

    resetBtn.onclick = () => {
        currentTurn = 0;
        turnCounter.textContent = 'Turno: 0';
        gameMessage.classList.add('hidden');
        isRunning = false;
        unlockEditors();
        clearExecLines();
        sendStart();
        ws.send(JSON.stringify({ action: 'stop' }));
    };

    replayBtn.onclick = requestReplay;
}

function disableControls() {
    nextBtn.disabled = true;
    autoBtn.disabled = true;
    stopBtn.disabled = true;
    resetBtn.disabled = true;
    replayBtn.disabled = true;
}

// --- Avvio -----------------------------------------------------------------------------------------

window.onload = async () => {
    await initPixi();
    initEditors();
    setupFileUploads();
    setupSaveButtons();
    setupExampleButtons();
    loadStats();

    // Validazione iniziale dei programmi di default
    validateCode('A');
    validateCode('B');

    // Chiude il messaggio di fine stage al click
    gameMessage.addEventListener('click', () => {
        gameMessage.classList.add('hidden');
    });

    connectBtn.onclick = connect;
};
