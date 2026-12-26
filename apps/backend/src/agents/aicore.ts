import { createHash } from 'node:crypto';

import type { ProviderSettings } from '../types/llm';

/** SAP AI Core tokens are cached and renewed this long before they expire. */
const TOKEN_RENEWAL_MARGIN_MS = 5 * 60_000;
const DEPLOYMENT_CACHE_TTL_MS = 5 * 60_000;
const DEFAULT_RESOURCE_GROUP = 'default';
const DEFAULT_API_VERSION = '2024-10-21';

type AiCoreCredentials = {
	baseUrl: string;
	authUrl: string;
	clientId: string;
	clientSecret: string;
	resourceGroup: string;
};

type CachedToken = { token: Promise<string>; expiresAt: number };
type AiCoreDeployment = {
	id: string;
	scenarioId?: string;
	configurationName?: string;
	details?: {
		resources?: {
			backend_details?: {
				model?: {
					name?: string;
				};
			};
		};
	};
};
type CachedDeployments = { deployments: Promise<AiCoreDeployment[]>; expiresAt: number };

const tokenCache = new Map<string, CachedToken>();
const deploymentCache = new Map<string, CachedDeployments>();

/**
 * Settings for calling a deployed SAP AI Core model through the OpenAI-compatible chat adapter.
 * Requests sent to `{baseURL}/chat/completions` are rewritten to
 * `{baseURL}/inference/deployments/{deploymentId}/chat/completions?api-version=...`.
 */
export function toAiCoreServingSettings(settings: ProviderSettings, modelId: string): ProviderSettings {
	const creds = resolveCredentials(settings);
	return {
		apiKey: '',
		baseURL: creds.baseUrl,
		fetch: authorizedAiCoreFetch(creds, modelId, settings.fetch ?? fetch),
	};
}

function resolveCredentials(settings: ProviderSettings): AiCoreCredentials {
	const extra = settings.credentials ?? {};
	const rawBaseUrl = settings.baseURL || process.env.AICORE_BASE_URL;
	const rawAuthUrl = extra.authUrl || process.env.AICORE_AUTH_URL;
	const clientId = extra.clientId || process.env.AICORE_CLIENT_ID;
	const clientSecret = extra.clientSecret || process.env.AICORE_CLIENT_SECRET;
	const resourceGroup = extra.resourceGroup || process.env.AICORE_RESOURCE_GROUP || DEFAULT_RESOURCE_GROUP;

	const missing: string[] = [];
	if (!rawBaseUrl) {
		missing.push('base_url / AICORE_BASE_URL');
	}
	if (!rawAuthUrl) {
		missing.push('auth_url / AICORE_AUTH_URL');
	}
	if (!clientId) {
		missing.push('client_id / AICORE_CLIENT_ID');
	}
	if (!clientSecret) {
		missing.push('client_secret / AICORE_CLIENT_SECRET');
	}
	if (missing.length > 0) {
		throw new Error(`SAP AI Core needs ${missing.join(', ')}`);
	}

	return {
		baseUrl: normalizeBaseUrl(rawBaseUrl!),
		authUrl: normalizeAuthUrl(rawAuthUrl!),
		clientId: clientId!,
		clientSecret: clientSecret!,
		resourceGroup,
	};
}

function normalizeBaseUrl(url: string): string {
	const stripped = url.trim().replace(/\/+$/, '');
	return stripped.endsWith('/v2') ? stripped : `${stripped}/v2`;
}

function normalizeAuthUrl(url: string): string {
	const stripped = url.trim().replace(/\/+$/, '');
	return stripped.endsWith('/oauth/token') ? stripped : `${stripped}/oauth/token`;
}

function authorizedAiCoreFetch(creds: AiCoreCredentials, modelId: string, baseFetch: typeof fetch): typeof fetch {
	return (async (input: string | URL, init?: RequestInit) => {
		const token = await getAccessToken(creds, baseFetch);
		const deploymentId = await resolveDeploymentId(creds, token, modelId, baseFetch);
		const rewrittenUrl = rewriteInferenceUrl(input, creds.baseUrl, deploymentId);
		const headers = new Headers(init?.headers);
		headers.set('Authorization', `Bearer ${token}`);
		headers.set('AI-Resource-Group', creds.resourceGroup);

		const response = await baseFetch(rewrittenUrl, { ...init, headers });
		if (response.ok) {
			return response;
		}
		return withOpenAIError(response);
	}) as typeof fetch;
}

function rewriteInferenceUrl(input: string | URL, baseUrl: string, deploymentId: string): string {
	const raw = typeof input === 'string' ? input : input.toString();
	const parsed = new URL(raw);
	if (parsed.pathname.endsWith('/chat/completions') && !parsed.pathname.includes('/inference/deployments/')) {
		const target = new URL(`${baseUrl}/inference/deployments/${encodeURIComponent(deploymentId)}/chat/completions`);
		target.search = parsed.search;
		if (!target.searchParams.has('api-version')) {
			target.searchParams.set('api-version', DEFAULT_API_VERSION);
		}
		return target.toString();
	}
	return raw;
}

async function resolveDeploymentId(
	creds: AiCoreCredentials,
	token: string,
	modelId: string,
	baseFetch: typeof fetch,
): Promise<string> {
	const deployments = await listRunningDeployments(creds, token, baseFetch);
	const byId = deployments.find((deployment) => deployment.id === modelId);
	if (byId) {
		return byId.id;
	}

	const normalized = modelId.toLowerCase();
	const byModelName = deployments.find((deployment) => {
		const name = deployment.details?.resources?.backend_details?.model?.name;
		return name === modelId || name?.toLowerCase() === normalized;
	});
	if (byModelName) {
		return byModelName.id;
	}

	const available = deployments
		.map((deployment) => deployment.details?.resources?.backend_details?.model?.name || deployment.id)
		.sort();
	throw new Error(
		`No running SAP AI Core deployment found for model '${modelId}' in resource group '${creds.resourceGroup}'. ` +
			`Available: ${available.length > 0 ? available.join(', ') : '(none)'}`,
	);
}

function listRunningDeployments(
	creds: AiCoreCredentials,
	token: string,
	baseFetch: typeof fetch,
): Promise<AiCoreDeployment[]> {
	const key = createHash('sha256').update([creds.baseUrl, creds.resourceGroup].join('\n')).digest('hex');
	const cached = deploymentCache.get(key);
	if (cached && Date.now() < cached.expiresAt) {
		return cached.deployments;
	}

	const request = fetchRunningDeployments(creds, token, baseFetch);
	const entry: CachedDeployments = {
		deployments: request,
		expiresAt: Date.now() + DEPLOYMENT_CACHE_TTL_MS,
	};
	request.catch(() => {
		deploymentCache.delete(key);
	});
	deploymentCache.set(key, entry);
	return request;
}

async function fetchRunningDeployments(
	creds: AiCoreCredentials,
	token: string,
	baseFetch: typeof fetch,
): Promise<AiCoreDeployment[]> {
	const response = await baseFetch(`${creds.baseUrl}/lm/deployments?status=RUNNING`, {
		headers: {
			Authorization: `Bearer ${token}`,
			'AI-Resource-Group': creds.resourceGroup,
		},
	});
	if (!response.ok) {
		throw new Error(`SAP AI Core could not list deployments: ${await describeFailure(response)}`);
	}
	const body = (await response.json()) as { resources?: AiCoreDeployment[] };
	return body.resources ?? [];
}

function getAccessToken(creds: AiCoreCredentials, baseFetch: typeof fetch): Promise<string> {
	const key = createHash('sha256')
		.update([creds.authUrl, creds.clientId, creds.clientSecret].join('\n'))
		.digest('hex');
	const cached = tokenCache.get(key);
	if (cached && Date.now() < cached.expiresAt) {
		return cached.token;
	}

	const request = requestOAuthToken(creds, baseFetch);
	const entry: CachedToken = {
		token: request.then(({ accessToken }) => accessToken),
		expiresAt: Number.POSITIVE_INFINITY,
	};
	request.then(
		({ expiresInSeconds }) => {
			entry.expiresAt = Date.now() + expiresInSeconds * 1000 - TOKEN_RENEWAL_MARGIN_MS;
		},
		() => tokenCache.delete(key),
	);
	tokenCache.set(key, entry);
	return entry.token;
}

async function requestOAuthToken(
	creds: AiCoreCredentials,
	baseFetch: typeof fetch,
): Promise<{ accessToken: string; expiresInSeconds: number }> {
	const response = await baseFetch(creds.authUrl, {
		method: 'POST',
		headers: {
			Authorization: `Basic ${Buffer.from(`${creds.clientId}:${creds.clientSecret}`).toString('base64')}`,
			'Content-Type': 'application/x-www-form-urlencoded',
		},
		body: new URLSearchParams({ grant_type: 'client_credentials' }).toString(),
	});
	if (!response.ok) {
		throw new Error(`SAP AI Core OAuth sign-in failed: ${await describeFailure(response)}`);
	}
	const body = (await response.json()) as { access_token: string; expires_in: number };
	return { accessToken: body.access_token, expiresInSeconds: body.expires_in };
}

async function withOpenAIError(response: Response): Promise<Response> {
	const text = await response.text();
	const parsed = parseJson<{ error?: { message?: string; code?: string }; message?: string }>(text);
	const body =
		parsed?.error?.message || !parsed?.message
			? text
			: JSON.stringify({ error: { message: parsed.message, code: String(response.status) } });
	const headers = new Headers(response.headers);
	headers.delete('content-length');
	return new Response(body, { status: response.status, statusText: response.statusText, headers });
}

function parseJson<T>(text: string): T | null {
	try {
		return JSON.parse(text) as T;
	} catch {
		return null;
	}
}

async function describeFailure(response: Response): Promise<string> {
	const text = await response.text().catch(() => '');
	return text ? `${response.status} ${text.slice(0, 500)}` : String(response.status);
}
