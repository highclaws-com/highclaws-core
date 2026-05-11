import express from 'express';
import { fileURLToPath } from 'url';
import { dirname, join } from 'path';
import CDP from 'chrome-remote-interface';

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const app = express();
const port = process.env.PORT || 8080;

const BROWSER_HOST = process.env.BROWSER_HOST || 'web_browser';
const BROWSER_PORT = parseInt(process.env.BROWSER_PORT || '9223', 10);
const STREAM_URL = process.env.BROWSER_STREAM_URL || '../web-browser-webrtc/?usr=admin&pwd=admin&cast=1&mute_chat=1';
const STREAM_HEALTH_URL = process.env.BROWSER_STREAM_HEALTH_URL || `http://${BROWSER_HOST}:8080/web-browser-webrtc/health`;
let browserColorScheme = 'light';

app.use(express.json());

const getClient = async (target) => {
  if (target) {
    return await CDP({ host: BROWSER_HOST, port: BROWSER_PORT, target });
  }
  return await CDP({ host: BROWSER_HOST, port: BROWSER_PORT });
};

const listTabs = async () => {
  const targets = await CDP.List({ host: BROWSER_HOST, port: BROWSER_PORT });
  return targets
    .filter((t) => t.type === 'page' || !t.type)
    .map((t) => ({
      id: t.id,
      title: t.title || 'Untitled',
      url: t.url || '',
      faviconUrl: t.faviconUrl || '',
      type: t.type || 'page'
    }));
};

const setTargetColorScheme = async (id, scheme = browserColorScheme, reload = false) => {
  let client;
  try {
    client = await getClient(id);
    await client.Emulation.setEmulatedMedia({
      features: [
        { name: 'prefers-color-scheme', value: scheme }
      ]
    });
    if (reload) {
      await client.Page.reload({ ignoreCache: false });
    }
    return { id, status: 'ok' };
  } catch (err) {
    console.error('API Error (color-scheme):', err);
    return { id, status: 'error', error: err.message };
  } finally {
    if (client) await client.close();
  }
};

app.get('/api/config', (req, res) => {
  res.json({ streamUrl: STREAM_URL });
});

app.get('/api/stream-status', async (req, res) => {
  try {
    const response = await fetch(STREAM_HEALTH_URL, { signal: AbortSignal.timeout(2000) });
    res.json({ streaming: response.ok });
  } catch (err) {
    res.json({ streaming: false, error: err.message });
  }
});

app.get('/api/tabs', async (req, res) => {
  try {
    res.json(await listTabs());
  } catch (err) {
    console.error('API Error (tabs):', err);
    res.status(500).json({ error: err.message });
  }
});

app.post('/api/switch-tab/:id', async (req, res) => {
  try {
    await CDP.Activate({ host: BROWSER_HOST, port: BROWSER_PORT, id: req.params.id });
    res.json({ status: 'ok' });
  } catch (err) {
    console.error('API Error (switch-tab):', err);
    res.status(500).json({ error: err.message });
  }
});

app.post('/api/close-tab/:id', async (req, res) => {
  try {
    await CDP.Close({ host: BROWSER_HOST, port: BROWSER_PORT, id: req.params.id });
    res.json({ status: 'ok' });
  } catch (err) {
    console.error('API Error (close-tab):', err);
    res.status(500).json({ error: err.message });
  }
});

app.post('/api/new-tab', async (req, res) => {
  try {
    const url = req.body?.url || 'https://www.google.com';
    const target = await CDP.New({ host: BROWSER_HOST, port: BROWSER_PORT, url: 'about:blank' });
    let client;
    try {
      client = await getClient(target.id);
      await client.Emulation.setEmulatedMedia({
        features: [
          { name: 'prefers-color-scheme', value: browserColorScheme }
        ]
      });
      await client.Page.navigate({ url });
    } finally {
      if (client) await client.close();
    }
    res.json({ status: 'ok', id: target.id });
  } catch (err) {
    console.error('API Error (new-tab):', err);
    res.status(500).json({ error: err.message });
  }
});

app.post('/api/back/:id?', async (req, res) => {
  let client;
  try {
    client = await getClient(req.params.id);
    const { Page } = client;
    const { currentIndex, entries } = await Page.getNavigationHistory();
    if (currentIndex > 0) {
      await Page.navigateToHistoryEntry({ entryId: entries[currentIndex - 1].id });
    }
    res.json({ status: 'ok' });
  } catch (err) {
    console.error('API Error (back):', err);
    res.status(500).json({ error: err.message });
  } finally {
    if (client) await client.close();
  }
});

app.post('/api/forward/:id?', async (req, res) => {
  let client;
  try {
    client = await getClient(req.params.id);
    const { Page } = client;
    const { currentIndex, entries } = await Page.getNavigationHistory();
    if (currentIndex < entries.length - 1) {
      await Page.navigateToHistoryEntry({ entryId: entries[currentIndex + 1].id });
    }
    res.json({ status: 'ok' });
  } catch (err) {
    console.error('API Error (forward):', err);
    res.status(500).json({ error: err.message });
  } finally {
    if (client) await client.close();
  }
});

app.post('/api/reload/:id?', async (req, res) => {
  let client;
  try {
    client = await getClient(req.params.id);
    await client.Page.reload({ ignoreCache: false });
    res.json({ status: 'ok' });
  } catch (err) {
    console.error('API Error (reload):', err);
    res.status(500).json({ error: err.message });
  } finally {
    if (client) await client.close();
  }
});

app.post('/api/color-scheme', async (req, res) => {
  const scheme = req.body?.scheme === 'dark' ? 'dark' : 'light';
  const reloadTargetId = req.body?.reloadTargetId;
  browserColorScheme = scheme;
  const targetIds = (await listTabs()).map((tab) => tab.id);
  const results = [];

  for (const id of targetIds) {
    results.push(await setTargetColorScheme(id, scheme, id === reloadTargetId));
  }

  res.json({ status: 'ok', scheme, results });
});

app.use(express.static(join(__dirname, 'dist')));

app.get('*', (req, res) => {
  res.sendFile(join(__dirname, 'dist', 'index.html'));
});

app.listen(port, () => {
  console.log(`ui_web_browser listening on port ${port}`);
});
