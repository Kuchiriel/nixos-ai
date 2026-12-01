import { Readable } from 'node:stream';

const MODULE = '/home/nixos/projects/nixos-ai/scripts/agent-hub.mjs';
let handlerPromise: Promise<(req: any, res: any) => Promise<void>> | null = null;

async function legacyHandler() {
  if (!handlerPromise) {
    process.env.AGENT_HUB_EMBED = '1';
    process.env.AGENTS_OC_URL ||= 'http://100.121.100.103:4599/';
    handlerPromise = import(/* @vite-ignore */ MODULE).then(m => m.handler);
  }
  return handlerPromise;
}

async function requestNode(request: Request, target: string, body: Buffer) {
  const req: any = Readable.from(body.length ? [body] : []);
  req.method = request.method;
  req.url = target;
  req.headers = Object.fromEntries(request.headers.entries());
  req.socket = { remoteAddress: '127.0.0.1' };
  return req;
}

export async function handleLegacy(request: Request, target: string): Promise<Response> {
  const handler = await legacyHandler();
  const body = Buffer.from(await request.arrayBuffer());
  const req = await requestNode(request, target, body);
  const route = target.split('?', 1)[0];
  const streaming = route === '/api/events/stream' || route === '/lab/stream';

  if (streaming) {
    let controller: ReadableStreamDefaultController<Uint8Array>;
    const stream = new ReadableStream<Uint8Array>({
      start(c) { controller = c; },
      cancel() { req.emit('close'); },
    });
    let status = 200;
    const headers = new Headers();
    let resolveHead: (r: Response) => void;
    const response = new Promise<Response>(resolve => { resolveHead = resolve; });
    const res: any = {
      writeHead(code: number, h: Record<string, string> = {}) {
        status = code;
        for (const [k, v] of Object.entries(h)) headers.set(k, v);
        queueMicrotask(() => resolveHead(new Response(stream, { status, headers })));
        return res;
      },
      write(chunk: any) {
        try { controller.enqueue(Buffer.from(chunk)); return true; } catch { return false; }
      },
      end(chunk?: any) {
        if (chunk) { try { controller.enqueue(Buffer.from(chunk)); } catch {} }
        try { controller.close(); } catch {}
        if (status !== 200) queueMicrotask(() => resolveHead(new Response(stream, { status, headers })));
      },
    };
    handler(req, res).catch(error => {
      try { controller.error(error); } catch {}
      resolveHead(Response.json({ error: String(error) }, { status: 500 }));
    });
    return response;
  }

  return new Promise<Response>(resolve => {
    const chunks: Buffer[] = [];
    let status = 200;
    const headers = new Headers();
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      const payload = Buffer.concat(chunks);
      resolve(new Response(status === 204 || status === 304 ? null : payload, { status, headers }));
    };
    const res: any = {
      writeHead(code: number, h: Record<string, string> = {}) {
        status = code;
        for (const [k, v] of Object.entries(h)) headers.set(k, v);
        return res;
      },
      write(chunk: any) { chunks.push(Buffer.from(chunk)); return true; },
      end(chunk?: any) { if (chunk) chunks.push(Buffer.from(chunk)); finish(); },
    };
    handler(req, res).catch(error => {
      if (done) return;
      status = 500;
      headers.set('Content-Type', 'application/json; charset=utf-8');
      chunks.push(Buffer.from(JSON.stringify({ error: String(error) })));
      finish();
    });
  });
}
