const http = require('http');
const { healthCheck } = require('./services/health');

const server = http.createServer((req, res) => {
  if (req.url === '/health') {
    const payload = JSON.stringify(healthCheck());
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(payload);
    return;
  }

  res.writeHead(200, { 'Content-Type': 'text/plain' });
  res.end('DVCS demo server is running');
});

server.listen(3000, () => {
  console.log('Server listening on port 3000');
});
