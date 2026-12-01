import { labFile } from '$lib/server/lab';
import { hubError } from '$lib/server/fleet';

export function GET() {
  try {
    return new Response(labFile('index.html'), {
      headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store, must-revalidate' },
    });
  } catch (error) {
    return Response.json({ error: hubError(error) }, { status: 404 });
  }
}
