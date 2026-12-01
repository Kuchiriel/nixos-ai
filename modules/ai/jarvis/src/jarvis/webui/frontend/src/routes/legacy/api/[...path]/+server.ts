import { handleLegacy } from '$lib/server/legacy-hub';

async function handle({ request, params, url }: { request: Request; params: { path?: string }; url: URL }) {
  return handleLegacy(request, '/api/' + (params.path || '') + url.search);
}

export { handle as GET, handle as POST, handle as PATCH, handle as DELETE };
