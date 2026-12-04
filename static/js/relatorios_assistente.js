(function () {
  var form = document.getElementById('riaForm');
  if (!form) return; // página diferente — script é carregado globalmente, igual ajuda.js

  var input = document.getElementById('riaInput');
  var log = document.getElementById('riaLog');
  var historico = [];

  function adicionarMensagem(texto, classe) {
    var div = document.createElement('div');
    div.className = 'ria-msg ' + classe;
    div.textContent = texto;
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
    return div;
  }

  function formatarDado(dados) {
    if (!dados) return;
    var div = document.createElement('div');
    div.className = 'ria-dado';
    if (typeof dados.total === 'number' && 'status' in dados) {
      div.innerHTML = '<b>' + dados.total + '</b> agendamento(s)' +
        (dados.status ? ' (' + dados.status + ')' : '') +
        ' de ' + dados.data_ini + ' a ' + dados.data_fim;
    } else if (typeof dados.total === 'number') {
      var valor = dados.total.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
      div.innerHTML = '<b>' + valor + '</b> de ' + dados.data_ini + ' a ' + dados.data_fim;
    } else {
      return;
    }
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
  }

  function perguntar(pergunta) {
    adicionarMensagem(pergunta, 'ria-msg--user');
    input.value = '';
    input.disabled = true;

    fetch('/admin/relatorios/assistente/perguntar', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pergunta: pergunta, historico: historico }),
    })
      .then(function (resp) { return resp.json().then(function (dados) { return { ok: resp.ok, dados: dados }; }); })
      .then(function (r) {
        if (!r.ok) {
          adicionarMensagem(r.dados.erro || 'Não consegui responder agora.', 'ria-msg--erro');
          return;
        }
        historico.push({ role: 'user', texto: pergunta });
        historico.push({ role: 'assistant', texto: r.dados.resposta });
        adicionarMensagem(r.dados.resposta, 'ria-msg--ia');
        formatarDado(r.dados.dados);
      })
      .catch(function () {
        adicionarMensagem('Não consegui me conectar agora. Tente de novo.', 'ria-msg--erro');
      })
      .finally(function () {
        input.disabled = false;
        input.focus();
      });
  }

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    var pergunta = input.value.trim();
    if (pergunta) perguntar(pergunta);
  });

  document.querySelectorAll('.ria-chip').forEach(function (chip) {
    chip.addEventListener('click', function () {
      perguntar(chip.getAttribute('data-pergunta'));
    });
  });
})();
