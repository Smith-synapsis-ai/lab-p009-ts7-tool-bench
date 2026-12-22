// A very small LSP client: initialize, open a file, wait for diagnostics, ask for a hover.
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const server = spawn('npx', ['typescript-language-server', '--stdio'], { stdio: ['pipe', 'pipe', 'inherit'] });
const waiting = new Map();
let nextId = 1;
let buffer = Buffer.alloc(0);
let onDiagnostics;
const diagnostics = new Promise((resolve) => (onDiagnostics = resolve));

function fail(message) {
  console.error(message);
  server.kill();
  process.exit(1);
}
function send(message) {
  const body = JSON.stringify({ jsonrpc: '2.0', ...message });
  server.stdin.write(`Content-Length: ${Buffer.byteLength(body)}\r\n\r\n${body}`);
}
function request(method, params) {
  const id = nextId++;
  send({ id, method, params });
  return new Promise((resolve) => waiting.set(id, resolve));
}
function receive(message) {
  if (message.method === 'textDocument/publishDiagnostics') {
    if (message.params.diagnostics.length > 0) onDiagnostics(message.params.diagnostics);
  } else if (message.method === 'window/logMessage' || message.method === 'window/showMessage') {
    console.log(`server: ${message.params.message}`);
  } else if (message.method && message.id !== undefined) {
    send({ id: message.id, result: null }); // a request from the server
  } else if (waiting.has(message.id)) {
    if (message.error) fail(`Error: ${message.error.message}`);
    waiting.get(message.id)(message.result);
  }
}
server.stdout.on('data', (chunk) => {
  buffer = Buffer.concat([buffer, chunk]);
  for (;;) {
    const end = buffer.indexOf('\r\n\r\n');
    if (end < 0) return;
    const length = Number(/Content-Length: (\d+)/i.exec(buffer.subarray(0, end).toString())[1]);
    if (buffer.length < end + 4 + length) return;
    const body = buffer.subarray(end + 4, end + 4 + length).toString();
    buffer = buffer.subarray(end + 4 + length);
    receive(JSON.parse(body));
  }
});
server.on('exit', (code) => fail(`Error: the language server stopped (exit ${code})`));
setTimeout(() => fail('Error: no complete answer from the language server after 60 s'), 60_000);

const uri = pathToFileURL('src/index.ts').href;
const rootUri = pathToFileURL(process.cwd()).href;
const { serverInfo } = await request('initialize', {
  processId: process.pid,
  rootUri,
  workspaceFolders: [{ uri: rootUri, name: 'fixture' }],
  capabilities: { textDocument: { publishDiagnostics: {}, hover: { contentFormat: ['plaintext', 'markdown'] } } },
});
console.log(`initialized ${serverInfo?.name ?? ''} ${serverInfo?.version ?? ''}`);
send({ method: 'initialized', params: {} });
send({
  method: 'textDocument/didOpen',
  params: { textDocument: { uri, languageId: 'typescript', version: 1, text: readFileSync('src/index.ts', 'utf8') } },
});

const found = await diagnostics;
console.log(`diagnostics: ${found.map((d) => `TS${d.code} ${d.message}`).join(' | ')}`);
const hover = await request('textDocument/hover', { textDocument: { uri }, position: { line: 0, character: 18 } });
const text = JSON.stringify(hover?.contents ?? null);
console.log(`hover: ${text}`);
if (!found.some((d) => String(d.code) === '2322')) fail('Error: TS2322 was not reported');
if (!text.includes('double(values: number[]): number[]')) fail('Error: the hover does not show the inferred type');
console.log('fixture-ok hover and TS2322');
server.removeAllListeners('exit');
server.kill();
process.exit(0);
