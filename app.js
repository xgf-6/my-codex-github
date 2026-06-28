const express = require('express');
const fs = require('fs');
const path = require('path');
const { execFile } = require('child_process');

const app = express();
app.use(express.json());

const ROOT = __dirname;
const DATA_DIR = path.join(ROOT, 'data');
const LIBRARY_FILE = path.join(DATA_DIR, 'library.json');
const SCAN_SCRIPT = path.join(ROOT, 'scan_books.py');
const EBOOK_DIR = 'E:/电子书汇总';

fs.mkdirSync(DATA_DIR, { recursive: true });

// ── Data helpers ──

function loadLibrary() {
  try {
    return JSON.parse(fs.readFileSync(LIBRARY_FILE, 'utf-8'));
  } catch { return { books: [], lastScan: null }; }
}

function saveLibrary(data) {
  fs.writeFileSync(LIBRARY_FILE, JSON.stringify(data, null, 2), 'utf-8');
}

// ── Serve frontend ──

app.use(express.static(path.join(ROOT, 'templates')));

// ── API: Get all books ──

app.get('/api/books', (req, res) => {
  const lib = loadLibrary();
  let books = lib.books || [];
  const q = (req.query.q || '').trim().toLowerCase();
  if (q) {
    books = books.filter(b =>
      (b.title || '').toLowerCase().includes(q) ||
      (b.author || '').toLowerCase().includes(q) ||
      (b.publisher || '').toLowerCase().includes(q) ||
      (b.notes || '').toLowerCase().includes(q)
    );
  }
  res.json({ books, lastScan: lib.lastScan || '', total: books.length });
});

// ── API: Rescan directory ──

app.post('/api/books', (req, res) => {
  execFile('python', [SCAN_SCRIPT], { timeout: 300000 }, (err, stdout, stderr) => {
    if (err) {
      return res.status(500).json({ error: '扫描失败: ' + (stderr || err.message) });
    }
    try {
      const scanned = JSON.parse(stdout);
      const lib = loadLibrary();
      const existing = {};
      (lib.books || []).forEach(b => { existing[b.id] = b; });

      const merged = scanned.books.map(function(book) {
        var old = existing[book.id];
        if (old) {
          ['publisher', 'year', 'isbn', 'notes', 'language', 'pages'].forEach(function(f) {
            if (!old[f] && book[f]) old[f] = book[f];
          });
          old.size = book.size;
          old.sizeDisplay = book.sizeDisplay;
          old.filepath = book.filepath;
          old.filename = book.filename;
          if (book.title && (old.autoExtracted || (old.title || '').length < 3)) old.title = book.title;
          if (book.author && (old.autoExtracted || !old.author)) old.author = book.author;
          if (old.autoExtracted === undefined) old.autoExtracted = true;
          return old;
        }
        return book;
      });

      lib.books = merged;
      lib.lastScan = new Date().toISOString();
      saveLibrary(lib);
      res.json({ message: `扫描完成，共 ${merged.length} 本`, books: merged, errors: scanned.errors || [], lastScan: lib.lastScan });
    } catch (e) {
      res.status(500).json({ error: '解析扫描结果失败: ' + e.message });
    }
  });
});

// ── API: Update a book ──


// ── API: Get single book ──
app.get('/api/books/:id', function(req, res) {
  var lib = loadLibrary();
  var book = (lib.books || []).find(function(b) { return b.id === req.params.id; });
  if (!book) return res.status(404).json({ error: '未找到该书' });
  res.json({ book: book });
});
app.put('/api/books/:id', (req, res) => {
  const lib = loadLibrary();
  const book = (lib.books || []).find(b => b.id === req.params.id);
  if (!book) return res.status(404).json({ error: '未找到该书' });

  ['title', 'author', 'publisher', 'year', 'isbn', 'pages', 'language', 'notes', 'rating'].forEach(f => {
    if (req.body[f] !== undefined) book[f] = req.body[f];
  });
  book.autoExtracted = false;
  saveLibrary(lib);
  res.json({ message: '更新成功', book });
});

// ── API: Delete a book ──

app.delete('/api/books/:id', (req, res) => {
  const lib = loadLibrary();
  const before = (lib.books || []).length;
  lib.books = (lib.books || []).filter(b => b.id !== req.params.id);
  if (lib.books.length < before) {
    saveLibrary(lib);
    return res.json({ message: '已删除' });
  }
  res.status(404).json({ error: '未找到该书' });
});

// ── API: Statistics ──

app.get('/api/stats', (req, res) => {
  const lib = loadLibrary();
  const books = lib.books || [];
  const formats = {};
  const languages = {};
  const publishers = new Set();
  let totalSize = 0;

  books.forEach(b => {
    const fmt = b.format || '未知';
    formats[fmt] = (formats[fmt] || 0) + 1;
    const lang = b.language || '未知';
    languages[lang] = (languages[lang] || 0) + 1;
    if (b.publisher) publishers.add(b.publisher);
    totalSize += b.size || 0;
  });

  res.json({
    total: books.length,
    formats,
    languages,
    publishers: Array.from(publishers).sort(),
    totalSize: formatSize(totalSize),
    lastScan: lib.lastScan || '',
  });
});



// ── Serve EPUB data for reader ──
app.get('/api/epub/:id', function(req, res) {
  var lib = loadLibrary();
  var book = (lib.books || []).find(function(b) { return b.id === req.params.id; });
  if (!book) return res.status(404).json({ error: '未找到该书' });
  var filepath = book.filepath;
  if (!filepath || !fs.existsSync(filepath)) return res.status(404).json({ error: '文件不存在' });
  res.setHeader('Content-Type', 'application/epub+zip');
  res.sendFile(filepath);
});

// ── Serve reader page ──
app.get('/reader', function(req, res) {
  res.sendFile(path.join(ROOT, 'templates', 'reader.html'));
});
// ── Serve e-book files ──
app.get('/api/file/:id', function(req, res) {
  var lib = loadLibrary();
  var book = (lib.books || []).find(function(b) { return b.id === req.params.id; });
  if (!book) return res.status(404).json({ error: '未找到该书' });
  var filepath = book.filepath;
  if (!filepath || !fs.existsSync(filepath)) {
    return res.status(404).json({ error: '文件不存在' });
  }
  var ext = (filepath.split('.').pop() || '').toLowerCase();
  var mimeMap = { pdf: 'application/pdf', epub: 'application/epub+zip', mobi: 'application/x-mobipocket-ebook' };
  var mime = mimeMap[ext] || 'application/octet-stream';
  var fname = encodeURIComponent(book.filename || filepath.split('\\').pop().split('/').pop());
  var disposition = ext === 'pdf' ? 'inline' : 'attachment';
  res.setHeader('Content-Disposition', disposition + "; filename*=UTF-8''" + fname);
  res.setHeader('Content-Type', mime);
  res.sendFile(filepath);
});
function formatSize(s) {
  if (s < 1024) return s + ' B';
  if (s < 1048576) return (s / 1024).toFixed(1) + ' KB';
  if (s < 1073741824) return (s / 1048576).toFixed(1) + ' MB';
  return (s / 1073741824).toFixed(1) + ' GB';
}

// ── Start up ──

const PORT = 5000;
app.listen(PORT, '127.0.0.1', () => {
  console.log(`电子书汇总 - 图书目录系统 http://127.0.0.1:${PORT}`);
  // Auto-scan on first start
  const lib = loadLibrary();
  if (!lib.books || lib.books.length === 0) {
    console.log('首次启动，自动扫描...');
    execFile('python', [SCAN_SCRIPT], { timeout: 300000 }, (err, stdout) => {
      if (!err) {
        try {
          const data = JSON.parse(stdout);
          if (data.books && data.books.length > 0) {
            lib.books = data.books;
            lib.lastScan = new Date().toISOString();
            saveLibrary(lib);
            console.log(`发现 ${data.books.length} 本图书`);
          }
        } catch {}
      }
    });
  } else {
    console.log(`已加载 ${lib.books.length} 本图书的缓存数据`);
  }
});
