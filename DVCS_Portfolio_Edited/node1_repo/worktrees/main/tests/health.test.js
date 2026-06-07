const { healthCheck } = require('../src/services/health');

const result = healthCheck();
console.log(result.status === 'ok' ? 'PASS' : 'FAIL');
