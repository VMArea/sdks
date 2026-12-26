// Real-API test harness: runs the control-plane code in this process with throwaway Postgres and Redis, real auth, real billing and the fake runtime, agent and node.
import { execFileSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const CP = resolve(process.env.CONTROL_PLANE_DIR ?? resolve(here, '../../../control-plane'));
const outFile = process.argv[2] ?? resolve(here, 'env.json');
const req = createRequire(`${CP}/package.json`);
const pg = req('pg');
const { Redis } = req('ioredis');
const { pino } = req('pino');
const imp = (p) => import(pathToFileURL(`${CP}/${p}`).href);

const containers = [];
function start(image, port, env, url) {
  const name = `vmarea-sdk-it-${randomBytes(4).toString('hex')}`;
  execFileSync('docker', ['run', '-d', '--rm', '--name', name, ...env.flatMap((e) => ['-e', e]), '-p', `127.0.0.1::${port}`, image], { stdio: 'ignore' });
  containers.push(name);
  const m = execFileSync('docker', ['port', name, `${port}/tcp`], { encoding: 'utf8' }).trim().split('\n')[0];
  return url(m.slice(m.lastIndexOf(':') + 1));
}
const cleanup = () => {
  for (const n of containers.splice(0)) try { execFileSync('docker', ['stop', '-t', '1', n], { stdio: 'ignore' }); } catch { /* gone */ }
};
process.on('exit', cleanup);
process.on('uncaughtException', (e) => console.error('uncaught', e));
for (const s of ['SIGINT', 'SIGTERM']) process.on(s, () => process.exit(0));

const dbUrl = start('postgres:17', 5432, ['POSTGRES_PASSWORD=test', 'POSTGRES_USER=test', 'POSTGRES_DB=test'], (p) => `postgresql://test:test@127.0.0.1:${p}/test`);
const redisUrl = start('redis:7-alpine', 6379, [], (p) => `redis://127.0.0.1:${p}`);

for (let i = 0; ; i++) {
  const c = new pg.Client({ connectionString: dbUrl });
  try { await c.connect(); await c.query('SELECT 1'); await c.end(); break; } catch { await c.end().catch(() => {}); if (i > 80) throw new Error('postgres not ready'); await new Promise((r) => setTimeout(r, 500)); }
}
const admin = new pg.Client({ connectionString: dbUrl });
await admin.connect();
await admin.query('DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;');
const ddl = execFileSync('pnpm', ['exec', 'prisma', 'migrate', 'diff', '--from-empty', '--to-schema', 'prisma/schema', '--script'], { cwd: CP, encoding: 'utf8', env: { ...process.env, DATABASE_URL: 'postgresql://x:x@127.0.0.1:5432/x' } });
await admin.query(ddl);
await admin.end();
await (await imp('scripts/lib/apply-sql.ts')).applySql(dbUrl);

const { buildApp } = await imp('src/app.ts');
const { loadConfig } = await imp('src/config.ts');
const { createPrisma } = await imp('src/platform/db.ts');
const { createQueues } = await imp('src/platform/queues.ts');
const { systemClock } = await imp('src/platform/clock.ts');
const { createAuthRuntime, registerAuthRuntime } = await imp('src/modules/auth/runtime.ts');
const { authModule } = await imp('src/modules/auth/index.ts');
const { orgsModule } = await imp('src/modules/orgs/index.ts');
const { apikeysModule } = await imp('src/modules/apikeys/index.ts');
const { billingModule } = await imp('src/modules/billing/index.ts');
const { catalogModule } = await imp('src/modules/catalog/index.ts');
const { ciModule } = await imp('src/modules/ci/index.ts');
const { createSandboxesModule } = await imp('src/modules/sandboxes/index.ts');
const { createVmsModule } = await imp('src/modules/vms/index.ts');
const { executeAction } = await imp('src/modules/vms/actions/executor.ts');
const { seedVmPlans } = await imp('src/modules/vms/seed.ts');
const { adminCredit } = await imp('src/modules/billing/admin.ts');
const { RuntimeError } = await imp('src/contracts/index.ts');
const { FakeRuntime } = await imp('tests/sandboxes/fake-runtime.ts');
const { FakeAgent, AGENT_TOKEN } = await imp('tests/sandboxes/fake-agent.ts');
const { FakeNode } = await imp('tests/vms/fakes.ts');

const prisma = createPrisma(dbUrl);
const redis = new Redis(redisUrl, { maxRetriesPerRequest: null });
const env = { NODE_ENV: 'test', DATABASE_URL: dbUrl, REDIS_URL: redisUrl, RATE_LIMIT_STORE: 'redis', RATE_LIMIT_MAX: process.env.HARNESS_RATE_LIMIT_MAX ?? '600', RATE_LIMIT_WINDOW_SECONDS: process.env.HARNESS_RATE_LIMIT_WINDOW ?? '60', LOG_LEVEL: 'silent' };
const config = loadConfig(env);
const logger = pino({ level: process.env.TEST_LOG ?? 'silent' });
const runtimeAuth = createAuthRuntime({ config, prisma, redis, clock: systemClock });
registerAuthRuntime({ config, prisma, redis, clock: systemClock }, runtimeAuth);

const runtime = new FakeRuntime(systemClock);
runtime.agentToken = AGENT_TOKEN;
const fault = { failures: 0, code: 'CAPACITY_UNAVAILABLE', retryAfterSeconds: 1, delayMs: 0, created: 0 };
const baseCreate = runtime.create.bind(runtime);
runtime.create = async (r) => {
  fault.created++;
  if (fault.delayMs) await new Promise((res) => setTimeout(res, fault.delayMs));
  if (fault.failures > 0) { fault.failures--; throw new RuntimeError(fault.code, 'injected', fault.retryAfterSeconds); }
  return baseCreate(r);
};
const agent = new FakeAgent();
await agent.start();
const node = new FakeNode();
const deps = { config, logger, clock: systemClock, prisma, redis, queues: createQueues(redis), auth: runtimeAuth.resolver, ports: { runtime, vmNode: node } };
const billingCtx = billingModule.context(deps);

const routedFetch = async (input, init) => {
  const url = new URL(typeof input === 'string' ? input : input instanceof URL ? input.href : input.url);
  if (url.origin === 'http://10.0.0.1') {
    const key = new Headers(init?.headers).get('x-api-key') ?? '';
    return Response.json({ sandboxID: url.pathname.split('/').pop(), envdAccessToken: AGENT_TOKEN, key });
  }
  if (!/^49983-[a-z0-9-]+\.vmarea\.app$/.test(url.host)) throw new Error(`unexpected host ${url.host}`);
  return fetch(`${agent.url}${url.pathname}${url.search}`, init);
};

const vmOptions = { dispatch: (ctx, id) => executeAction(ctx, id), notify: async () => {} };
const sealKey = Buffer.alloc(32, 9);
const app = await buildApp(deps, [authModule, orgsModule, apikeysModule, billingModule, catalogModule, ciModule, createSandboxesModule(sealKey, { fetchImpl: routedFetch, limits: { fileBytes: 1024 * 1024 } }), createVmsModule(vmOptions)]);

await prisma.region.upsert({ where: { code: 'eu-central' }, update: {}, create: { code: 'eu-central', name: 'Europe (Central)', countryCode: 'DE' } });
await prisma.sandboxCell.create({ data: { id: 'fra1', regionCode: 'eu-central', hostClass: 'zen4', sandboxDomain: 'vmarea.app', engineApiUrl: 'http://10.0.0.1', engineAdminSecretRef: 'ref' } });
await prisma.sandboxTemplate.create({ data: { id: 'tpl_base', scope: 'PUBLIC', name: 'base', defaultVcpu: 2, defaultMemoryMib: 4096, maxVcpu: 16, maxMemoryMib: 32768, builds: { create: { cellId: 'fra1', hostClass: 'zen4', minMemoryMib: 512, maxMemoryMib: 32768, maxVcpu: 16, diskMib: 20480, planDiskMib: 20480, engineTemplateId: 'eng-base', engineBuildId: 'b1', status: 'READY', current: true } } } });
await seedVmPlans(prisma);
await (await imp('scripts/lib/seed-prices.ts')).seedPrices(prisma);
const loc = await prisma.location.create({ data: { id: 'loc_fra', code: 'de-germany', regionCode: 'eu-central', name: 'Frankfurt', countryCode: 'DE' } });
const nd = await prisma.node.create({ data: { id: 'node_1', locationId: loc.id, name: 'n1', host: 'h', apiTokenId: 't', apiTokenSecretEnc: 's', dhcpApiUrl: 'u', dhcpApiTokenEnc: 't', storage: 'local', isoStorage: 'iso', backupStorage: 'backup', backupNamespace: 'fra', maxVms: 50, vmidHighWater: 100, acceptingNew: true, reservedRamMib: 16_384, reconcileMode: 'enforce', vcpuThreads: 256, ramMib: 1_048_576, diskGib: 50_000, capacityRefreshedAt: new Date(), foreignRamMib: 0, foreignVcpu: 0, foreignDiskGib: 0, foreignAllVisible: true } });
await prisma.ipPool.create({ data: { id: 'pool_1', nodeId: nd.id, subnet: '203.0.113.0/24', gateway: '203.0.113.1', subnetMask: '255.255.255.0', dns: '1.1.1.1,9.9.9.9', rangeStart: '203.0.113.10', rangeEnd: '203.0.113.60' } });
await prisma.ipAddress.createMany({ data: Array.from({ length: 40 }, (_, i) => ({ id: `ip_${i}`, poolId: 'pool_1', address: `203.0.113.${10 + i}`, status: 'FREE' })) });
await prisma.image.create({ data: { id: 'img_ubuntu', key: 'ubuntu-24', slug: 'ubuntu-24-04', name: 'Ubuntu 24.04', version: '24.04', family: 'LINUX', kind: 'OS', sortOrder: 1 } });
await prisma.imageReplica.createMany({ data: [{ id: 'rep_1', imageId: 'img_ubuntu', nodeId: nd.id, vmid: 98001, status: 'ready' }] });
await prisma.vmPlanLocation.createMany({ data: (await prisma.vmPlan.findMany()).map((p) => ({ planCode: p.code, locationId: loc.id })) });

await app.listen({ host: '127.0.0.1', port: 0 });
const apiPort = app.server.address().port;
const apiUrl = `http://127.0.0.1:${apiPort}`;

// A front door that presents the compat host, so the compat rewrite applies without DNS changes.
const compatProxy = createServer((rq, rs) => {
  const up = (globalThis.require ?? req)('node:http').request({ host: '127.0.0.1', port: apiPort, method: rq.method, path: rq.url, headers: { ...rq.headers, host: 'api.vmarea.app' } }, (r) => { rs.writeHead(r.statusCode, r.headers); r.pipe(rs); });
  up.on('error', () => { rs.statusCode = 502; rs.end(); });
  rq.pipe(up);
});
await new Promise((r) => compatProxy.listen(0, '127.0.0.1', r));
const compatUrl = `http://127.0.0.1:${compatProxy.address().port}`;

// Guest-agent front door for SDK flows that talk to the sandbox directly: any token is accepted, the request log shows what the client sent.
const agentLog = [];
const agentFront = createServer((rq, rs) => {
  agentLog.push({ method: rq.method, url: rq.url, type: rq.headers['content-type'], hasToken: Boolean(rq.headers['x-access-token'] ?? rq.headers['authorization']) });
  const up = req('node:http').request(`${agent.url}${rq.url}`, { method: rq.method, headers: Object.fromEntries(Object.entries({ ...rq.headers, 'x-access-token': AGENT_TOKEN }).filter(([k]) => k !== 'host')) }, (r) => { rs.writeHead(r.statusCode, r.headers); r.pipe(rs); });
  up.on('error', () => { rs.statusCode = 502; rs.end(); });
  rq.pipe(up);
});
await new Promise((r) => agentFront.listen(0, '127.0.0.1', r));
const agentUrl = `http://127.0.0.1:${agentFront.address().port}`;

let seq = 0;
async function newOrg({ scopes = ['sandboxes:read', 'sandboxes:write', 'templates:write', 'vms:read', 'vms:write', 'vms:power', 'billing:read', 'ci:read', 'ci:write'], fundMinor = '100000', currency = 'USD', verified = true } = {}) {
  const email = `u${randomBytes(5).toString('hex')}@example.com`;
  const ip = `10.9.${Math.floor(seq / 250)}.${(seq++ % 250) + 1}`;
  const send = (method, url, body, cookies) => app.inject({ method, url, remoteAddress: ip, ...(body ? { payload: body } : {}), headers: cookies ? { cookie: `vma_session=${cookies.s}; vma_csrf=${cookies.c}`, 'x-csrf-token': cookies.c } : {} });
  await send('POST', '/v1/auth/email-code', { email, turnstileToken: 'ok' });
  const v = await send('POST', '/v1/auth/email-code/verify', { email, code: runtimeAuth.workos.lastCode(email) });
  if (v.statusCode !== 200) throw new Error(`sign-in failed ${v.body}`);
  const ck = Object.fromEntries(v.cookies.map((c) => [c.name, c.value]));
  const orgId = v.json().activeOrgId;
  await prisma.billingAccount.upsert({ where: { orgId }, create: { orgId, currency, currencyLockedAt: new Date(), ...(verified ? { cardVerifiedAt: new Date() } : {}) }, update: { currency, currencyLockedAt: new Date(), ...(verified ? { cardVerifiedAt: new Date() } : {}) } });
  await prisma.billingProfile.upsert({ where: { orgId }, create: { orgId, legalName: 'Harness Ltd', isBusiness: true, email, countryCode: 'DE' }, update: {} });
  if (BigInt(fundMinor) > 0n) await adminCredit(billingCtx, { id: 'staff_1', role: 'BILLING_ADMIN', requestId: 'req_harness' }, { kind: 'MANUAL', orgId, idempotencyKey: randomBytes(8).toString('hex'), amountMinor: BigInt(fundMinor), reference: 'harness', reason: 'harness funding of account', approvedBy: 'staff_2' });
  const k = await send('POST', '/v1/org/api-keys', { name: 'harness', scopes }, { s: ck.vma_session, c: ck.vma_csrf });
  if (k.statusCode !== 201) throw new Error(`key failed ${k.body}`);
  return { orgId, apiKey: k.json().secret, keyId: k.json().id };
}

const control = createServer(async (rq, rs) => {
  const chunks = [];
  for await (const c of rq) chunks.push(c);
  const body = chunks.length ? JSON.parse(Buffer.concat(chunks).toString()) : {};
  const send = (code, obj) => rs.writeHead(code, { 'content-type': 'application/json' }).end(JSON.stringify(obj));
  try {
    if (rq.url === '/org') return send(200, await newOrg(body));
    if (rq.url === '/runtime/fault') { Object.assign(fault, { failures: 0, delayMs: 0, code: 'CAPACITY_UNAVAILABLE', retryAfterSeconds: 1, created: 0 }, body); return send(200, fault); }
    if (rq.url === '/runtime/stats') return send(200, { createCalls: fault.created, sandboxes: runtime.sandboxes.size });
    if (rq.url === '/runtime/calls') return send(200, { calls: runtime.calls });
    if (rq.url === '/agent/files') { for (const [k, v] of Object.entries(body.set ?? {})) agent.files.set(k, Buffer.from(v)); return send(200, { files: [...agent.files.keys()] }); }
    if (rq.url === '/agent/state') return send(200, { starts: agent.starts, files: Object.fromEntries([...agent.files].map(([k, v]) => [k, v.toString('base64')])), removed: agent.removed, aborted: agent.aborted });
    if (rq.url === '/db/sandbox') return send(200, await prisma.sandbox.findMany({ where: { orgId: body.orgId }, select: { id: true, status: true, endsAt: true } }));
    if (rq.url === '/fund') { await adminCredit(billingCtx, { id: 'staff_1', role: 'BILLING_ADMIN', requestId: 'req_harness' }, { kind: 'MANUAL', orgId: body.orgId, idempotencyKey: randomBytes(8).toString('hex'), amountMinor: BigInt(body.minor), reference: 'harness', reason: 'harness funding of account', approvedBy: 'staff_2' }); return send(200, {}); }
    if (rq.url === '/agent/log') return send(200, { log: agentLog.splice(0) });
    if (rq.url === '/db/ledger') return send(200, (await prisma.$queryRawUnsafe('select 1 as ok')).length);
    send(404, { error: 'unknown control route' });
  } catch (e) {
    send(500, { error: String(e?.stack ?? e) });
  }
});
await new Promise((r) => control.listen(0, '127.0.0.1', r));

const bootstrap = await newOrg();
writeFileSync(outFile, JSON.stringify({ apiUrl: `${apiUrl}/v1`, compatUrl, agentUrl, controlUrl: `http://127.0.0.1:${control.address().port}`, apiKey: bootstrap.apiKey, orgId: bootstrap.orgId }, null, 2));
console.log(`harness ready: ${outFile}`);
setInterval(() => {}, 1 << 30);
