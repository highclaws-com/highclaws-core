/**
 * File Browser API Endpoints
 * --------------------------------------------------------------------------------
 * METHOD | API PATH                     | DESCRIPTION
 * --------------------------------------------------------------------------------
 * POST   | /api/upload                  | File uploads
 * GET    | /api/files                   | Directory listing with pagination
 * GET    | /api/locate                  | Locate a specific file and return its page
 * GET    | /api/file/content            | Download/view file content
 * PUT    | /api/file/content            | Atomic write/save file
 * --------------------------------------------------------------------------------
 */

const express = require('express');
const cors = require('cors');
const fs = require('fs/promises');
const fsSync = require('fs');
const path = require('path');
const multer = require('multer');
const crypto = require('crypto');
const { spawn, execFile } = require('child_process');
const { promisify } = require('util');
const wopiRoutes = require('./wopi');
const execFileAsync = promisify(execFile);

const PORT = process.env.PORT || 8971;
const PAGE_LIMIT = parseInt(process.env.PAGE_LIMIT) || 20;
const MAX_UPLOAD_MB = parseInt(process.env.MAX_UPLOAD_MB) || 50;
const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;
const MAX_UPLOAD_STRING = `${MAX_UPLOAD_MB}mb`;

const ROOT = process.env.ROOT;
const HLS_DIR = process.env.HLS_DIR || '/tmp/file-browser-hls';
const DIRECT_PLAY_MAX_WIDTH = parseInt(process.env.DIRECT_PLAY_MAX_WIDTH) || 1280;
const DIRECT_PLAY_MAX_HEIGHT = parseInt(process.env.DIRECT_PLAY_MAX_HEIGHT) || 720;
const DIRECT_PLAY_MAX_VIDEO_BITRATE = (parseInt(process.env.DIRECT_PLAY_MAX_VIDEO_BITRATE_KBPS) || 2500) * 1000;
const DIRECT_PLAY_MAX_AUDIO_BITRATE = (parseInt(process.env.DIRECT_PLAY_MAX_AUDIO_BITRATE_KBPS) || 192) * 1000;
const DIRECT_PLAY_MAX_FPS = parseInt(process.env.DIRECT_PLAY_MAX_FPS) || 30;
let hlsProcess = null;
let hlsState = { status: 'idle', error: '', version: 0 };

const app = express();
app.use(cors());
app.use(express.json());

// Hardened path resolver:
// - Rejects null bytes
// - Checks path boundary with separator (prevents /storage_evil bypass)
// - Resolves symlinks to prevent escape via symlink
const resolveSafePath = async (userPath) => {
    // Null byte sanitization
    if (userPath.includes('\0')) {
        throw new Error('Invalid path: null byte detected');
    }

    const safePath = path.resolve(ROOT, userPath.replace(/^\//, ''));

    // Boundary check with separator to prevent off-by-one
    if (safePath !== ROOT && !safePath.startsWith(ROOT + path.sep)) {
        throw new Error('Invalid path');
    }

    // Resolve symlinks to check the real destination
    try {
        const realPath = await fs.realpath(safePath);
        if (realPath !== ROOT && !realPath.startsWith(ROOT + path.sep)) {
            throw new Error('Invalid path: symlink escape detected');
        }
        return realPath;
    } catch (err) {
        // Path doesn't exist yet (e.g., new file write) — verify the parent
        if (err.code === 'ENOENT') {
            const parentDir = path.dirname(safePath);
            const realParent = await fs.realpath(parentDir);
            if (realParent !== ROOT && !realParent.startsWith(ROOT + path.sep)) {
                throw new Error('Invalid path: symlink escape detected');
            }
            return path.join(realParent, path.basename(safePath));
        }
        throw err;
    }
};

// Add WOPI endpoints before other middleware so body parsing doesn't conflict
wopiRoutes(app, resolveSafePath, MAX_UPLOAD_STRING);

const stopHlsProcess = () => {
    if (hlsProcess && !hlsProcess.killed) {
        hlsProcess.kill('SIGTERM');
    }
    hlsProcess = null;
};

const resetHlsDir = async () => {
    stopHlsProcess();
    await fs.rm(HLS_DIR, { recursive: true, force: true });
    await fs.mkdir(HLS_DIR, { recursive: true });
};

const isHlsPlaylistReady = async () => {
    try {
        const playlist = await fs.readFile(path.join(HLS_DIR, 'index.m3u8'), 'utf8');
        return playlist.includes('#EXTINF:') && playlist.includes('.ts');
    } catch {
        return false;
    }
};

const hlsContentType = (name) => {
    if (name.endsWith('.m3u8')) return 'application/vnd.apple.mpegurl';
    if (name.endsWith('.ts')) return 'video/mp2t';
    return 'application/octet-stream';
};

const probeVideo = async (filePath) => {
    const { stdout } = await execFileAsync('ffprobe', [
        '-v', 'error',
        '-show_entries', 'stream=codec_type,codec_name,pix_fmt,width,height,bit_rate,r_frame_rate,profile',
        '-of', 'json',
        filePath,
    ]);
    return JSON.parse(stdout).streams || [];
};

const canStreamOriginalFile = async (filePath) => {
    try {
        const ext = path.extname(filePath).slice(1).toLowerCase();
        if (!['mp4', 'm4v', 'mov'].includes(ext)) return false;

        const streams = await probeVideo(filePath);
        const video = streams.find(stream => stream.codec_type === 'video');
        const audio = streams.find(stream => stream.codec_type === 'audio');

        const videoBitrate = Number(video?.bit_rate || 0);
        const audioBitrate = Number(audio?.bit_rate || 0);
        const [fpsNum, fpsDen] = (video?.r_frame_rate || '0/0').split('/').map(Number);
        const fps = fpsNum && fpsDen ? fpsNum / fpsDen : 0;

        return video?.codec_name === 'h264'
            && video?.pix_fmt === 'yuv420p'
            && video.width <= DIRECT_PLAY_MAX_WIDTH
            && video.height <= DIRECT_PLAY_MAX_HEIGHT
            && (!videoBitrate || videoBitrate <= DIRECT_PLAY_MAX_VIDEO_BITRATE)
            && (!fps || fps <= DIRECT_PLAY_MAX_FPS)
            && (!audio || (
                ['aac', 'mp3'].includes(audio.codec_name)
                && (!audioBitrate || audioBitrate <= DIRECT_PLAY_MAX_AUDIO_BITRATE)
            ));
    } catch (err) {
        console.error(`[ffprobe] ${err.message}`);
        return false;
    }
};

// File uploads: writes with .incomplete suffix, renames on success
const upload = multer({
    storage: multer.diskStorage({
        destination: async (req, file, cb) => {
            try {
                const dir = req.query.dir || '/';
                const targetPath = await resolveSafePath(dir);
                cb(null, targetPath);
            } catch (err) {
                cb(err);
            }
        },
        filename: (req, file, cb) => {
            file.originalname = Buffer.from(file.originalname, 'latin1').toString('utf8');
            cb(null, file.originalname + '.incomplete');
        }
    }),
    limits: { fileSize: MAX_UPLOAD_BYTES }
});

app.post('/api/upload', (req, res, next) => {
    upload.single('file')(req, res, (err) => {
        if (err instanceof multer.MulterError) {
            return res.status(400).json({ error: `Upload error: ${err.message}` });
        } else if (err) {
            return res.status(500).json({ error: err.message || 'Unknown upload error' });
        }
        next();
    });
}, async (req, res) => {
    try {
        if (!req.file) {
            return res.status(400).json({ error: 'No file uploaded' });
        }

        // Rename from .incomplete to final name
        const incompletePath = req.file.path;
        const finalPath = incompletePath.replace(/\.incomplete$/, '');
        await fs.rename(incompletePath, finalPath);

        req.file.path = finalPath;
        req.file.filename = req.file.originalname;
        res.status(200).json({ message: 'File uploaded successfully', file: req.file });
    } catch (err) {
        console.error(err);
        if (req.file) {
            await fs.unlink(req.file.path).catch(() => {});
        }
        res.status(500).json({ error: err.message || 'Upload failed' });
    }
});

// Dir listing with pagination and broken-file tolerance
app.get('/api/files', async (req, res) => {
    try {
        const dir = req.query.dir || '/';
        const targetPath = await resolveSafePath(dir);
        const page = parseInt(req.query.page) || 1;
        const limit = PAGE_LIMIT;
        const sortBy = req.query.sortBy || 'name'; // name, size, mtime
        const sortOrder = req.query.sortOrder || 'asc'; // asc, desc

        const entries = await fs.readdir(targetPath, { withFileTypes: true });

        // To sort by size or mtime, we need stats for all files in the directory
        const allItems = await Promise.allSettled(entries.map(async (f) => {
            const fullPath = path.join(targetPath, f.name);
            const stat = await fs.stat(fullPath);
            return {
                name: f.name,
                isDir: f.isDirectory(),
                size: stat.size,
                mtime: stat.mtime,
                path: path.join(dir, f.name).replace(/\\/g, '/')
            };
        }));

        let fileList = allItems
            .filter(r => r.status === 'fulfilled')
            .map(r => r.value);

        // Sorting logic
        fileList.sort((a, b) => {
            // Always keep directories at the top
            if (a.isDir && !b.isDir) return -1;
            if (!a.isDir && b.isDir) return 1;

            let comparison = 0;
            if (sortBy === 'size') {
                comparison = a.size - b.size;
            } else if (sortBy === 'mtime') {
                comparison = new Date(a.mtime) - new Date(b.mtime);
            } else {
                comparison = a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' });
            }

            return sortOrder === 'desc' ? -comparison : comparison;
        });

        const totalItems = fileList.length;
        const totalPages = Math.ceil(totalItems / limit) || 1;
        const startIndex = (page - 1) * limit;
        const pagedItems = fileList.slice(startIndex, startIndex + limit);

        res.json({
            items: pagedItems,
            pagination: { page, limit, totalItems, totalPages },
        });
    } catch (err) {
        console.error(err);
        res.status(500).json({ error: 'Cannot read directory' });
    }
});

// Locate a specific file and return the directory content on the correct page
app.get('/api/locate', async (req, res) => {
    try {
        const userPath = decodeURIComponent(req.query.path || '');
        if (!userPath) return res.status(400).json({ error: 'Path is required' });
        const sortBy = req.query.sortBy || 'name';
        const sortOrder = req.query.sortOrder || 'asc';

        const fullPath = await resolveSafePath(userPath);
        const stat = await fs.stat(fullPath);

        const isDir = stat.isDirectory();
        const dirPath = isDir ? userPath : path.dirname(userPath);
        const fileName = isDir ? null : path.basename(userPath);

        const targetDir = await resolveSafePath(dirPath);
        const entries = await fs.readdir(targetDir, { withFileTypes: true });

        const allItems = await Promise.allSettled(entries.map(async (f) => {
            const fPath = path.join(targetDir, f.name);
            const fStat = await fs.stat(fPath);
            return {
                name: f.name,
                isDir: f.isDirectory(),
                size: fStat.size,
                mtime: fStat.mtime,
                path: path.join(dirPath, f.name).replace(/\\/g, '/')
            };
        }));

        let fileList = allItems
            .filter(r => r.status === 'fulfilled')
            .map(r => r.value);

        // Apply same sorting logic
        fileList.sort((a, b) => {
            if (a.isDir && !b.isDir) return -1;
            if (!a.isDir && b.isDir) return 1;
            let comparison = 0;
            if (sortBy === 'size') {
                comparison = a.size - b.size;
            } else if (sortBy === 'mtime') {
                comparison = new Date(a.mtime) - new Date(b.mtime);
            } else {
                comparison = a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' });
            }
            return sortOrder === 'desc' ? -comparison : comparison;
        });

        const limit = PAGE_LIMIT;
        let page = 1;

        if (fileName) {
            const index = fileList.findIndex(e => e.name === fileName);
            if (index !== -1) {
                page = Math.floor(index / limit) + 1;
            }
        }

        const totalItems = fileList.length;
        const totalPages = Math.ceil(totalItems / limit) || 1;
        const startIndex = (page - 1) * limit;
        const pagedItems = fileList.slice(startIndex, startIndex + limit);

        const targetFile = fileList.find(f => f.name === fileName);

        res.json({
            dir: dirPath,
            file: targetFile,
            items: pagedItems,
            pagination: { page, limit, totalItems, totalPages }
        });
    } catch (err) {
        console.error(err);
        res.status(404).json({ error: 'File not found' });
    }
});

// Content-Disposition + nosniff + cache-control
app.get('/api/file/content', async (req, res) => {
    try {
        const filePath = req.query.path;
        if (!filePath) return res.status(400).json({ error: 'Path is required' });

        const targetPath = await resolveSafePath(filePath);
        const fileName = path.basename(targetPath);

        res.sendFile(targetPath, {
            headers: {
                'Content-Disposition': `inline; filename="${encodeURIComponent(fileName)}"`,
                'X-Content-Type-Options': 'nosniff',
                'Cache-Control': 'private, no-cache',
            }
        }, (err) => {
            if (err) {
                console.error(err);
                if (!res.headersSent) res.status(404).json({ error: 'File not found' });
            }
        });
    } catch (err) {
        console.error(err);
        res.status(500).json({ error: 'Invalid path' });
    }
});

app.get('/api/file/playback/start', async (req, res) => {
    try {
        const filePath = req.query.path;
        if (!filePath) return res.status(400).json({ error: 'Path is required' });

        const targetPath = await resolveSafePath(filePath);
        if (await canStreamOriginalFile(targetPath)) {
            const ext = path.extname(targetPath).slice(1).toLowerCase();
            return res.json({
                status: 'ready',
                type: ext,
                url: `file/content?path=${encodeURIComponent(filePath)}`,
            });
        }

        const version = Date.now();
        const indexPath = path.join(HLS_DIR, 'index.m3u8');
        const segmentPath = path.join(HLS_DIR, `segment_${version}_%05d.ts`);

        await resetHlsDir();
        hlsState = { status: 'processing', error: '', version };

        const proc = spawn('ffmpeg', [
            '-hide_banner',
            '-loglevel', 'warning',
            '-fflags', '+genpts',
            '-i', targetPath,
            '-map', '0:v:0',
            '-map', '0:a:0?',
            '-vf', "fps=30,scale='min(1280,iw)':-2",
            '-c:v', 'libx264',
            '-preset', 'ultrafast',
            '-crf', '28',
            '-pix_fmt', 'yuv420p',
            '-g', '120',
            '-keyint_min', '120',
            '-sc_threshold', '0',
            '-force_key_frames', 'expr:gte(t,n_forced*4)',
            '-c:a', 'aac',
            '-b:a', '96k',
            '-f', 'hls',
            '-hls_time', '4',
            '-hls_list_size', '0',
            '-hls_playlist_type', 'event',
            '-hls_flags', 'independent_segments',
            '-hls_segment_filename', segmentPath,
            indexPath,
        ], { stdio: ['ignore', 'ignore', 'pipe'] });
        hlsProcess = proc;

        proc.stderr.on('data', data => {
            console.error(`[ffmpeg hls] ${data.toString().trim()}`);
        });

        proc.on('close', code => {
            if (hlsProcess === proc) {
                console.log(`[ffmpeg hls] exited with code ${code}`);
                hlsState = code === 0
                    ? { status: 'complete', error: '', version }
                    : { status: 'error', error: `ffmpeg exited with code ${code}`, version };
                hlsProcess = null;
            }
        });

        proc.on('error', err => {
            if (hlsProcess === proc) {
                console.error(`[ffmpeg hls] failed to start: ${err.message}`);
                hlsState = { status: 'error', error: err.message, version };
                hlsProcess = null;
            }
        });

        res.json({ status: 'processing', statusUrl: 'file/playback/status' });
    } catch (err) {
        console.error(err);
        stopHlsProcess();
        hlsState = { status: 'error', error: 'Failed to prepare video stream', version: hlsState.version };
        res.status(500).json({ error: 'Failed to prepare video stream' });
    }
});

app.get('/api/file/playback/status', async (req, res) => {
    if (hlsState.status === 'complete' || (hlsState.status === 'processing' && await isHlsPlaylistReady())) {
        return res.json({
            status: 'ready',
            type: 'm3u8',
            url: `file/hls/index.m3u8?v=${hlsState.version}`,
        });
    }
    if (hlsState.status === 'error') {
        return res.status(500).json({ status: 'error', error: hlsState.error || 'Video stream preparation failed' });
    }
    res.json({ status: hlsState.status });
});

app.post('/api/file/playback/stop', async (req, res) => {
    stopHlsProcess();
    hlsState = { status: 'idle', error: '', version: hlsState.version };
    res.json({ status: 'stopped' });
});

app.get('/api/file/hls/:name', async (req, res) => {
    try {
        const name = req.params.name;
        if (!/^index\.m3u8$|^segment_\d+_\d{5}\.ts$/.test(name)) {
            return res.status(400).json({ error: 'Invalid HLS file' });
        }

        const targetPath = path.join(HLS_DIR, name);
        res.sendFile(targetPath, {
            headers: {
                'Content-Type': hlsContentType(name),
                'Cache-Control': 'no-store',
            }
        }, (err) => {
            if (err && !res.headersSent) res.status(404).json({ error: 'HLS file not ready' });
        });
    } catch (err) {
        console.error(err);
        res.status(500).json({ error: 'Failed to serve HLS file' });
    }
});

// Atomic write: temp file then rename
app.put('/api/file/content', express.text({ type: '*/*', limit: MAX_UPLOAD_STRING }), async (req, res) => {
    let tmpPath;
    try {
        const filePath = req.query.path;
        if (!filePath) return res.status(400).json({ error: 'Path is required' });

        const targetPath = await resolveSafePath(filePath);

        tmpPath = targetPath + '.tmp.' + crypto.randomBytes(6).toString('hex');
        await fs.writeFile(tmpPath, req.body);
        await fs.rename(tmpPath, targetPath);

        res.status(200).json({ message: 'File saved successfully' });
    } catch (err) {
        console.error(err);
        if (tmpPath) await fs.unlink(tmpPath).catch(() => {});
        res.status(500).json({ error: 'Failed to save file' });
    }
});

const server = app.listen(PORT, '0.0.0.0', () => {
    console.log(`Minimal Storage Backend running on http://0.0.0.0:${PORT}`);
});

server.on('error', (err) => {
    console.error('Server error event:', err);
});
