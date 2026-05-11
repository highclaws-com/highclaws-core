import express from 'express';
import { fileURLToPath } from 'url';
import { dirname, join } from 'path';
import CDP from 'chrome-remote-interface';

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const app = express();
const port = 8080;

const BROWSER_HOST = process.env.BROWSER_HOST || 'web_browser';
const BROWSER_PORT = parseInt(process.env.BROWSER_PORT || '9223', 10);

const getClient = async () => {
  return await CDP({ host: BROWSER_HOST, port: BROWSER_PORT });
};

// --- Browser Control API ---

app.post('/api/back', async (req, res) => {
  let client;
  try {
    client = await getClient();
    const { Page } = client;
    const { currentIndex, entries } = await Page.getNavigationHistory();

    if (currentIndex > 0) {
      await Page.navigateToHistoryEntry({ entryId: entries[currentIndex - 1].id });
      res.json({ status: 'ok' });
    } else {
      res.json({ status: 'at_start', message: 'No history to go back to' });
    }
  } catch (err) {
    console.error('API Error (back):', err);
    res.status(500).json({ error: err.message });
  } finally {
    if (client) await client.close();
  }
});

app.post('/api/forward', async (req, res) => {
  let client;
  try {
    client = await getClient();
    const { Page } = client;
    const { currentIndex, entries } = await Page.getNavigationHistory();

    if (currentIndex < entries.length - 1) {
      await Page.navigateToHistoryEntry({ entryId: entries[currentIndex + 1].id });
      res.json({ status: 'ok' });
    } else {
      res.json({ status: 'at_end', message: 'No history to go forward to' });
    }
  } catch (err) {
    console.error('API Error (forward):', err);
    res.status(500).json({ error: err.message });
  } finally {
    if (client) await client.close();
  }
});

app.get('/api/history', async (req, res) => {
    let client;
    try {
      client = await getClient();
      const { Page } = client;
      const { entries } = await Page.getNavigationHistory();
      res.json(entries.map(e => ({ title: e.title, url: e.url })));
    } catch (err) {
      console.error('API Error (history):', err);
      res.status(500).json({ error: err.message });
    } finally {
        if (client) await client.close();
    }
  });

app.get('/api/tabs', async (req, res) => {
    try {
      const targets = await CDP.List({ host: BROWSER_HOST, port: BROWSER_PORT });
      res.json(targets
        .filter(t => t.type === 'page')
        .map(t => ({ id: t.id, title: t.title, url: t.url })));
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
      console.error('API Error (switch):', err);
      res.status(500).json({ error: err.message });
    }
});

app.post('/api/close-tab/:id', async (req, res) => {
    try {
      await CDP.Close({ host: BROWSER_HOST, port: BROWSER_PORT, id: req.params.id });
      res.json({ status: 'ok' });
    } catch (err) {
      console.error('API Error (close):', err);
      res.status(500).json({ error: err.message });
    }
});

app.post('/api/new-tab', async (req, res) => {
    try {
      const target = await CDP.New({ host: BROWSER_HOST, port: BROWSER_PORT, url: 'https://www.google.com' });
      res.json({ status: 'ok', id: target.id });
    } catch (err) {
      console.error('API Error (new-tab):', err);
      res.status(500).json({ error: err.message });
    }
});

app.use(express.static(__dirname));

app.get('*', (req, res) => {
  res.sendFile(join(__dirname, 'index.html'));
});

app.listen(port, () => {
  console.log(`Web browser demo microservice listening on port ${port}`);
});
