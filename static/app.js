(() => {
  const navButtons = Array.from(document.querySelectorAll('[data-view-target]'));
  const overviewView = document.getElementById('overview-view');
  const patchView = document.getElementById('patch-view');
  const breadcrumb = document.getElementById('breadcrumb-current');

  function navigate(view, updateAddress = true) {
    const patchIsActive = view === 'patch';
    overviewView.hidden = patchIsActive;
    patchView.hidden = !patchIsActive;
    breadcrumb.textContent = patchIsActive ? 'Patch firmware' : 'Overview';

    navButtons.forEach((button) => {
      const active = button.dataset.viewTarget === (patchIsActive ? 'patch' : 'overview');
      if (button.classList.contains('nav-link')) {
        button.classList.toggle('is-active', active);
        if (active) button.setAttribute('aria-current', 'page');
        else button.removeAttribute('aria-current');
      }
    });

    if (updateAddress) {
      const nextHash = patchIsActive ? '#patch' : '#overview';
      if (window.location.hash !== nextHash) history.replaceState(null, '', nextHash);
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  navButtons.forEach((button) => {
    button.addEventListener('click', () => navigate(button.dataset.viewTarget));
  });
  document.querySelectorAll('[data-open-patch]').forEach((button) => {
    button.addEventListener('click', () => navigate('patch'));
  });
  window.addEventListener('hashchange', () => {
    navigate(window.location.hash === '#patch' ? 'patch' : 'overview', false);
  });
  navigate(window.location.hash === '#patch' ? 'patch' : 'overview', false);

  const form = document.getElementById('patch-form');
  const fileInput = document.getElementById('firmware');
  const dropZone = document.getElementById('drop-zone');
  const browseButton = document.getElementById('browse-button');
  const selectedFileCard = document.getElementById('selected-file');
  const selectedName = document.getElementById('selected-name');
  const selectedSize = document.getElementById('selected-size');
  const removeFileButton = document.getElementById('remove-file');
  const patchButton = document.getElementById('patch-button');
  const resultPanel = document.getElementById('result-panel');
  const resultIcon = document.getElementById('result-icon');
  const resultLabel = document.getElementById('result-label');
  const resultTitle = document.getElementById('result-title');
  const resultMessage = document.getElementById('result-message');
  const downloadButton = document.getElementById('download-result');
  const auditDetails = document.getElementById('audit-details');
  const auditContent = document.getElementById('audit-content');
  const auditButton = document.getElementById('download-audit');
  let auditText = '';
  const maxBytes = Number(form.dataset.maxUploadMb || 128) * 1024 * 1024;
  let outputBlob = null;
  let outputFilename = '';

  function formatBytes(size) {
    if (size < 1024) return `${size} bytes`;
    if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
    return `${(size / (1024 * 1024)).toFixed(2)} MB`;
  }

  function clearResult() {
    resultPanel.hidden = true;
    resultPanel.removeAttribute('data-state');
    outputBlob = null;
    outputFilename = '';
    auditText = '';
    auditDetails.hidden = true;
    auditContent.textContent = '';
    downloadButton.hidden = true;
  }

  function showResult(state, title, message) {
    resultPanel.hidden = false;
    resultPanel.dataset.state = state;
    resultTitle.textContent = title;
    resultMessage.textContent = message;
    const labels = {
      success: 'PATCH COMPLETE',
      already_patched: 'NO CHANGES MADE',
      partial: 'SAFETY CHECK STOPPED',
      error: 'CHECK THE FILE',
    };
    const icons = { success: '✓', already_patched: '!', partial: '!', error: '×' };
    resultLabel.textContent = labels[state] || 'PATCH STATUS';
    resultIcon.textContent = icons[state] || '!';
    downloadButton.hidden = state !== 'success' || !outputBlob;
  }

  function selectedFile() {
    return fileInput.files && fileInput.files.length ? fileInput.files[0] : null;
  }

  function updateSelectedFile() {
    clearResult();
    const file = selectedFile();
    selectedFileCard.hidden = !file;
    if (!file) {
      patchButton.disabled = true;
      patchButton.removeAttribute('title');
      return;
    }

    selectedName.textContent = file.name;
    selectedSize.textContent = `${formatBytes(file.size)} · ready to check`;
    if (file.size > maxBytes) {
      selectedSize.textContent = `${formatBytes(file.size)} · exceeds the ${Math.round(maxBytes / (1024 * 1024))} MB limit`;
      patchButton.disabled = true;
      patchButton.title = 'Choose a smaller file to continue.';
    } else {
      patchButton.disabled = false;
      patchButton.removeAttribute('title');
    }
  }

  fileInput.addEventListener('change', updateSelectedFile);
  browseButton.addEventListener('click', (event) => {
    event.stopPropagation();
    fileInput.click();
  });
  removeFileButton.addEventListener('click', () => {
    fileInput.value = '';
    updateSelectedFile();
    fileInput.focus();
  });
  dropZone.addEventListener('click', (event) => {
    if (event.target.closest('button')) return;
    fileInput.click();
  });
  ['dragenter', 'dragover'].forEach((eventName) => {
    dropZone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropZone.classList.add('is-dragging');
    });
  });
  ['dragleave', 'dragend'].forEach((eventName) => {
    dropZone.addEventListener(eventName, (event) => {
      event.preventDefault();
      if (!dropZone.contains(event.relatedTarget)) dropZone.classList.remove('is-dragging');
    });
  });
  dropZone.addEventListener('drop', (event) => {
    event.preventDefault();
    dropZone.classList.remove('is-dragging');
    const files = event.dataTransfer && event.dataTransfer.files;
    if (!files || !files.length) return;
    const transfer = new DataTransfer();
    transfer.items.add(files[0]);
    fileInput.files = transfer.files;
    updateSelectedFile();
  });

  function triggerDownload() {
    if (!outputBlob || !outputFilename) return;
    const objectUrl = URL.createObjectURL(outputBlob);
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = outputFilename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1500);
  }

  downloadButton.addEventListener('click', triggerDownload);
  auditButton.addEventListener('click', () => {
    if (!auditText) return;
    const url = URL.createObjectURL(new Blob([auditText], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `${outputFilename}.audit.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1500);
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const file = selectedFile();
    if (!file || file.size > maxBytes) return;

    clearResult();
    patchButton.disabled = true;
    patchButton.classList.add('is-loading');
    patchButton.setAttribute('aria-busy', 'true');
    patchButton.innerHTML = '<span class="loading-dot" aria-hidden="true">◌</span> Checking &amp; patching';

    try {
      const response = await fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        headers: { Accept: 'application/json, application/octet-stream' },
      });
      const contentType = response.headers.get('content-type') || '';

      if (contentType.includes('application/json')) {
        const payload = await response.json();
        showResult(payload.status || 'error', payload.title || 'Could not patch file', payload.message || 'Please try again with a compatible firmware image.');
      } else if (response.ok) {
        const audit = JSON.parse(response.headers.get('X-Patch-Audit'));
        if (!audit || !audit.output_sha256) throw new Error('Missing audit');
        auditText = JSON.stringify(audit, null, 2) + '\n';
        auditContent.textContent = auditText;
        auditDetails.hidden = false;
        outputBlob = await response.blob();
        outputFilename = response.headers.get('X-Output-Filename') || `${file.name.replace(/\.[^.]*$/, '')}_patched.bin`;
        showResult('success', 'Patch applied and verified', `${outputFilename} is ready to download · ${formatBytes(outputBlob.size)}. Byte checks passed; hardware boot and RTSP are not tested. See the audit below.`);
      } else {
        showResult('error', 'Upload could not be completed', 'Please check the file and try again.');
      }
      resultPanel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    } catch (_error) {
      showResult('error', 'Connection interrupted', 'The firmware could not be checked. Please retry when the patcher is available.');
    } finally {
      patchButton.classList.remove('is-loading');
      patchButton.removeAttribute('aria-busy');
      patchButton.innerHTML = 'Check &amp; patch <svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M4 10h11m-4.5-4.5L15 10l-4.5 4.5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
      patchButton.disabled = !selectedFile() || selectedFile().size > maxBytes;
    }
  });
})();
