function healthCheck() {
  return {
    status: 'ok',
    service: 'dvcs-demo-app',
    timestamp: new Date().toISOString()
  };
}

module.exports = { healthCheck };
