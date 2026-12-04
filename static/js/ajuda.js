// Central de Ajuda — painel lateral (drawer) compartilhado pelos links
// "Como funciona?" (help_link, dentro das telas) e pelo botão "?" da
// topbar, mais os recursos específicos da Central (busca) e da página de
// um manual (sumário com destaque, feedback). Carregado uma vez em
// base.html, em toda tela do admin — cada pedaço se liga sozinho só se os
// elementos correspondentes existirem na página atual.
(function () {
  'use strict';

  // ── Painel lateral (drawer) ──────────────────────────────────────────
  var scrim = document.getElementById('ajudaScrim');
  var drawer = document.getElementById('ajudaDrawer');
  var drawerTitulo = document.getElementById('ajudaDrawerTitulo');
  var drawerBody = document.getElementById('ajudaDrawerBody');
  var drawerClose = document.getElementById('ajudaDrawerClose');
  var elementoComFocoAntes = null;

  function abrirDrawer(titulo) {
    if (!scrim) return;
    drawerTitulo.textContent = titulo || 'Ajuda';
    elementoComFocoAntes = document.activeElement;
    scrim.classList.add('aberto');
    document.addEventListener('keydown', _onKeydown);
    setTimeout(function () { drawerClose.focus(); }, 10);
  }

  function fecharDrawer() {
    if (!scrim) return;
    scrim.classList.remove('aberto');
    document.removeEventListener('keydown', _onKeydown);
    if (elementoComFocoAntes && elementoComFocoAntes.focus) elementoComFocoAntes.focus();
  }

  function _onKeydown(e) {
    if (e.key === 'Escape') { fecharDrawer(); return; }
    if (e.key !== 'Tab' || !drawer) return;
    // Foco preso dentro do painel enquanto aberto.
    var focaveis = drawer.querySelectorAll('button, a[href], [tabindex]:not([tabindex="-1"])');
    if (!focaveis.length) return;
    var primeiro = focaveis[0], ultimo = focaveis[focaveis.length - 1];
    if (e.shiftKey && document.activeElement === primeiro) { ultimo.focus(); e.preventDefault(); }
    else if (!e.shiftKey && document.activeElement === ultimo) { primeiro.focus(); e.preventDefault(); }
  }

  if (scrim) {
    scrim.addEventListener('click', function (e) { if (e.target === scrim) fecharDrawer(); });
  }
  if (drawerClose) drawerClose.addEventListener('click', fecharDrawer);

  function mostrarSecaoNoDrawer(slug, secaoId) {
    if (!drawerBody) return;
    drawerBody.innerHTML = '<p style="color:var(--text-muted);font-size:.85rem">Carregando…</p>';
    abrirDrawer('Ajuda');
    fetch('/admin/ajuda/' + encodeURIComponent(slug) + '/secao/' + encodeURIComponent(secaoId))
      .then(function (resp) { return resp.ok ? resp.text() : Promise.reject(resp.status); })
      .then(function (html) { drawerBody.innerHTML = html; })
      .catch(function () {
        drawerBody.innerHTML = '<p style="color:var(--text-muted);font-size:.85rem">' +
          'Não foi possível carregar esse conteúdo agora.</p>';
      });
  }

  function mostrarListaNoDrawer(relacionados) {
    if (!drawerBody) return;
    abrirDrawer('Ajuda nesta tela');
    var html = '<ul class="ajuda-drawer__lista">';
    relacionados.forEach(function (rel) {
      rel.contextos.forEach(function (ctx) {
        html += '<li><button type="button" data-slug="' + rel.slug + '" data-secao="' + ctx.secao + '">' +
          '<strong style="display:block;color:var(--gold)">' + (ctx.rotulo || rel.titulo) + '</strong>' +
          '<span style="font-size:.78rem;color:var(--text-muted)">' + rel.titulo + '</span>' +
          '</button></li>';
      });
    });
    html += '</ul>';
    drawerBody.innerHTML = html;
    drawerBody.querySelectorAll('.ajuda-drawer__lista button').forEach(function (btn) {
      btn.addEventListener('click', function () {
        mostrarSecaoNoDrawer(btn.dataset.slug, btn.dataset.secao);
      });
    });
  }

  // Delegação: qualquer .ajuda-link (help_link) na página, mesmo adicionado depois.
  document.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('.ajuda-link') : null;
    if (btn) mostrarSecaoNoDrawer(btn.dataset.ajudaSlug, btn.dataset.ajudaSecao);
  });

  // ── Botão "?" da topbar ───────────────────────────────────────────────
  var topbarBtn = document.getElementById('ajudaTopbarBtn');
  if (topbarBtn) {
    topbarBtn.addEventListener('click', function () {
      var relacionadosRaw = topbarBtn.getAttribute('data-relacionados');
      var relacionados = [];
      try { relacionados = JSON.parse(relacionadosRaw || '[]'); } catch (e) { relacionados = []; }
      if (!relacionados.length) {
        window.location.href = '/admin/ajuda';
        return;
      }
      if (relacionados.length === 1 && relacionados[0].contextos.length === 1) {
        mostrarSecaoNoDrawer(relacionados[0].slug, relacionados[0].contextos[0].secao);
      } else {
        mostrarListaNoDrawer(relacionados);
      }
    });
  }

  // ── Pontinho de "novidade" no item Ajuda da sidebar ──────────────────
  var dot = document.getElementById('ajudaDot');
  var linkAjudaSidebar = document.getElementById('sidebarAjudaLink');
  if (dot && linkAjudaSidebar) {
    var atualizadoEm = dot.getAttribute('data-atualizado');
    if (atualizadoEm) {
      var ultimaVisita = null;
      try { ultimaVisita = localStorage.getItem('ajudaUltimaVisita'); } catch (e) { /* ambiente sem storage */ }
      var ha14dias = new Date();
      ha14dias.setDate(ha14dias.getDate() - 14);
      var dataAtualizacao = new Date(atualizadoEm + 'T00:00:00');
      var aindaRecente = dataAtualizacao >= ha14dias;
      var naoVisitadoDesde = !ultimaVisita || ultimaVisita < atualizadoEm;
      if (aindaRecente && naoVisitadoDesde) dot.style.display = '';
    }
    linkAjudaSidebar.addEventListener('click', function () {
      try { localStorage.setItem('ajudaUltimaVisita', new Date().toISOString().slice(0, 10)); } catch (e) { /* ignora */ }
    });
  }

  // ── Central de Ajuda: busca (filtro no navegador, sem acento) ────────
  var busca = document.getElementById('ajudaBuscaInput');
  if (busca) {
    var removerAcentos = function (s) {
      return (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
    };
    busca.addEventListener('input', function () {
      var termo = removerAcentos(busca.value.trim());
      var algumVisivel = false;
      document.querySelectorAll('.ajuda-grupo').forEach(function (grupo) {
        var algumNoGrupo = false;
        grupo.querySelectorAll('.ajuda-mcard').forEach(function (card) {
          var bate = !termo || (card.getAttribute('data-busca') || '').indexOf(termo) !== -1;
          card.style.display = bate ? '' : 'none';
          if (bate) algumNoGrupo = true;
        });
        grupo.style.display = algumNoGrupo ? '' : 'none';
        if (algumNoGrupo) algumVisivel = true;
      });
      var vazio = document.getElementById('ajudaVazio');
      if (vazio) vazio.style.display = algumVisivel ? 'none' : '';
    });
  }

  // ── Página do manual: sumário com <details> no celular ───────────────
  var tocMobileSelect = document.getElementById('ajudaTocMobile');
  if (tocMobileSelect) {
    tocMobileSelect.addEventListener('change', function () {
      var alvo = document.getElementById(tocMobileSelect.value);
      if (alvo) alvo.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  }

  // ── Página do manual: destaque da seção visível no sumário ───────────
  var doc = document.querySelector('.ajuda-doc');
  if (doc && 'IntersectionObserver' in window) {
    var links = Array.prototype.slice.call(document.querySelectorAll('.ajuda-toc a'));
    if (links.length) {
      var titulos = doc.querySelectorAll('h2[id]');
      var observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          links.forEach(function (a) {
            a.classList.toggle('ativo', a.getAttribute('href') === '#' + entry.target.id);
          });
        });
      }, { rootMargin: '-96px 0px -70% 0px' });
      titulos.forEach(function (h2) { observer.observe(h2); });
    }
  }

  // ── Página do manual: imagens abrem em tamanho real numa aba nova ────
  if (doc) {
    doc.querySelectorAll('img').forEach(function (img) {
      img.addEventListener('click', function () { window.open(img.src, '_blank'); });
    });
  }

  // ── Página do manual: feedback "Este manual ajudou?" ─────────────────
  var feedback = document.getElementById('ajudaFeedback');
  if (feedback) {
    feedback.querySelectorAll('button[data-util]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var slug = feedback.getAttribute('data-slug');
        fetch('/admin/ajuda/' + encodeURIComponent(slug) + '/feedback', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ util: btn.dataset.util === '1' }),
        }).catch(function () { /* feedback é melhor-esforço, não trava a tela */ });
        feedback.querySelector('.ajuda-feedback-msg').textContent = 'Obrigado pelo retorno!';
        feedback.querySelectorAll('button[data-util]').forEach(function (b) { b.disabled = true; });
      });
    });
  }
})();
