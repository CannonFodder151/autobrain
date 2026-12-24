const https = require('https');
const crypto = require('crypto');
const fs = require('fs');

const COMPANY_ID = 'df33b840-b692-45ba-9a95-62d2341c95e6';
const MASTER_KEY_PATH = '/paperclip/instances/default/secrets/master.key';
const DB_HOST = process.env.DB_HOST || 'paperclip2-db-1';
const DB_USER = process.env.DB_USER || 'paperclip2';
const DB_NAME = process.env.DB_NAME || 'paperclip2';
const DB_PASSWORD = process.env.DB_PASSWORD;
if (!DB_PASSWORD) {
  throw new Error('DB_PASSWORD must be set via environment (never commit DB credentials)');
}
const PG_PATH = '/app/node_modules/.pnpm/pg@8.18.0/node_modules/pg';

const COLORS = {
  success: 0x2ECC71,
  info: 0x3498DB,
  blocked: 0xE74C3C,
  warning: 0xF39C12,
  deploy: 0x9B59B6,
};

async function decryptSecret(secretKey) {
  const masterKeyB64 = fs.readFileSync(MASTER_KEY_PATH, 'utf8').trim();
  const masterKey = Buffer.from(masterKeyB64, 'base64');
  
  const { Client } = require(PG_PATH);
  const client = new Client({ host: DB_HOST, user: DB_USER, database: DB_NAME, password: DB_PASSWORD });
  await client.connect();
  
  const res = await client.query(
    'SELECT cv.material FROM company_secret_versions cv JOIN company_secrets cs ON cs.id = cv.secret_id WHERE cs.company_id = $1 AND cs.key = $2 ORDER BY cv.version DESC LIMIT 1;',
    [COMPANY_ID, secretKey]
  );
  
  await client.end();
  
  if (res.rows.length === 0) {
    throw new Error('Secret ' + secretKey + ' not found');
  }
  
  const material = res.rows[0].material;
  const iv = Buffer.from(material.iv, 'base64');
  const authTag = Buffer.from(material.tag, 'base64');
  const ciphertext = Buffer.from(material.ciphertext, 'base64');
  
  const decipher = crypto.createDecipheriv('aes-256-gcm', masterKey, iv);
  decipher.setAuthTag(authTag);
  let decrypted = Buffer.concat([decipher.update(ciphertext), decipher.final()]);
  return decrypted.toString('utf8');
}

async function postToWebhook(webhookUrl, payload) {
  return new Promise((resolve, reject) => {
    const url = new URL(webhookUrl);
    const options = {
      hostname: url.hostname,
      port: 443,
      path: url.pathname + url.search,
      method: 'POST',
      headers: { 'Content-Type': 'application/json' }
    };
    
    const req = https.request(options, (res) => {
      let data = '';
      res.on('data', c => data += c);
      res.on('end', () => resolve({ status: res.statusCode, data }));
    });
    
    req.on('error', reject);
    req.write(JSON.stringify(payload));
    req.end();
  });
}

async function main() {
  const [,, channel, title, description, color, issueId] = process.argv;
  
  if (!channel || !title || !description) {
    console.error('Usage: node discord_poster.js <channel> <title> <description> [color] [issueId]');
    console.error('Colors:', Object.keys(COLORS).join(', '));
    process.exit(1);
  }
  
  const colorHex = COLORS[color] || COLORS.info;
  
  try {
    const webhookUrl = await decryptSecret('discord_updates_reporter_webhook');
    
    const payload = {
      embeds: [{
        title: title,
        description: description + (issueId ? '\n\nIssue: ' + issueId : ''),
        color: colorHex,
        timestamp: new Date().toISOString(),
        footer: { text: 'AutoBrain Paperclip' }
      }]
    };
    
    const result = await postToWebhook(webhookUrl, payload);
    console.log('Discord post ' + (result.status === 200 || result.status === 204 ? 'success' : 'failed') + ': ' + result.status);
  } catch (err) {
    console.error('Discord post error:', err.message);
    process.exit(1);
  }
}

main();