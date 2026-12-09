const API = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '');

export const getToken = () => localStorage.getItem('rtr-token') || '';

export function setSession(token, user) {
  localStorage.setItem('rtr-token', token);
  localStorage.setItem('rtr-user', JSON.stringify(user));
}

export function clearSession() {
  localStorage.removeItem('rtr-token');
  localStorage.removeItem('rtr-user');
}

export const getStoredUser = () => {
  try {
    return JSON.parse(localStorage.getItem('rtr-user') || 'null');
  } catch {
    return null;
  }
};

export async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };

  if (getToken()) {
    headers.Authorization = `Bearer ${getToken()}`;
  }

  if (options.body && !(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
  }

  const response = await fetch(`${API}/api${path}`, {
    ...options,
    headers
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(data.detail || data.message || `Request failed (${response.status})`);
  }

  return data;
}

export function normalizeProperty(p) {
  const images = Array.isArray(p.images) ? p.images.filter(Boolean) : [];
  const firstImage = p.image || images[0] || '';

  return {
    ...p,
    id: String(p.id ?? p.sourcePropertyId ?? ''),
    lat: Number(p.latitude ?? p.lat ?? 0),
    lng: Number(p.longitude ?? p.lng ?? 0),
    address: p.addressText || p.address || [p.locality, p.city, p.state].filter(Boolean).join(', '),
    owner: p.owner || p.seller || p.ownerName || 'Property contact',
    verified: Boolean(p.verified),
    posted: p.posted || '',
    image: firstImage,
    images: images.length ? images : (firstImage ? [firstImage] : []),
    type: p.type || p.propertyType || 'Property',
    beds: Number(p.beds ?? p.bedrooms ?? 0),
    baths: Number(p.baths ?? p.bathrooms ?? 0),
    area: Number(p.area ?? p.areaSqFt ?? 0),
    amenities: Array.isArray(p.amenities) ? p.amenities : [],
    available: p.available || p.availableFrom || 'Availability not specified',
    furnishing: p.furnishing || 'Not specified',
    deposit: Number(p.deposit || 0),
    maintenance: Number(p.maintenance || 0),
    brokerage: Number(p.brokerage || 0)
  };
}
