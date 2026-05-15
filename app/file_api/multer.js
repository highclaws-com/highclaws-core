const multer = require('multer');

function registerMulterRoutes(app, webdav, normalizeUserPath, options = {}) {
  const maxUploadMb = Number(options.maxUploadMb || process.env.MAX_UPLOAD_MB || 50);
  const maxUploadBytes = maxUploadMb * 1024 * 1024;

  const upload = multer({
    storage: multer.memoryStorage(),
    limits: { fileSize: maxUploadBytes }
  });

  app.post('/api/upload', (req, res, next) => {
    upload.single('file')(req, res, (err) => {
      if (err instanceof multer.MulterError) {
        return res.status(400).json({ error: `Upload error: ${err.message}` });
      }
      if (err) return res.status(500).json({ error: err.message || 'Unknown upload error' });
      next();
    });
  }, async (req, res) => {
    try {
      if (!req.file) return res.status(400).json({ error: 'No file uploaded' });

      const originalName = Buffer.from(req.file.originalname, 'latin1').toString('utf8');
      const targetPath = normalizeUserPath(req.query.dir || '/', originalName);
      await webdav.put(targetPath, req.file.buffer, req.file.mimetype || 'application/octet-stream');
      res.json({ message: 'File uploaded successfully', file: { filename: originalName, path: targetPath, size: req.file.size } });
    } catch (err) {
      res.status(500).json({ error: err.message || 'Upload failed' });
    }
  });
}

module.exports = { registerMulterRoutes };
