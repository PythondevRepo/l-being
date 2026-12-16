// Mode CodeMirror personalizzata per il linguaggio L-Being.
// Evidenzia: comandi (move/turn/fire/repeat/endrepeat), direzioni, rnd, numeri, commenti #.
// Tutte le keyword sono case-insensitive, come la grammatica Lark (flag 'i').
(function () {
    'use strict';

    var KEYWORDS = {
        'move': true, 'turn': true, 'fire': true,
        'repeat': true, 'endrepeat': true
    };
    var DIRECTIONS = {
        'nord': true, 'sud': true, 'est': true, 'ovest': true,
        'nordest': true, 'nordovest': true, 'sudest': true, 'sudovest': true
    };
    // Parola completa seguida da spazio/fine-riga/cosa non letterale
    var WORD = /^[a-zA-Z]+(?![a-zA-Z])/;
    var NUMBER = /^\d+/;

    CodeMirror.defineMode('lbeing', function () {
        return {
            token: function (stream) {
                // Commento: dal # fino a fine riga
                if (stream.peek() === '#') {
                    stream.skipToEnd();
                    return 'comment';
                }
                if (stream.eatSpace()) {
                    return null;
                }
                if (stream.match(NUMBER)) {
                    return 'number';
                }
                var m = stream.match(WORD);
                if (m) {
                    var word = m[0].toLowerCase();
                    if (word === 'rnd') {
                        return 'atom';       // rnd -> stile "atalante"/evidenziato
                    }
                    if (KEYWORDS[word]) {
                        return 'keyword';    // comandi -> stile keyword
                    }
                    if (DIRECTIONS[word]) {
                        return 'lbeing-dir'; // direzioni -> classe custom .cm-lbeing-dir
                    }
                    return 'error';           // parola sconosciuta: evidenzia il typo
                }
                // Qualsiasi altro carattere
                stream.next();
                return null;
            }
        };
    });

    CodeMirror.defineMIME('text/x-lbeing', 'lbeing');
})();
