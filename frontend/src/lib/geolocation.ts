/**
 * Helper module for native browser Geolocation API interaction.
 */

export interface GpsCoordinates {
  lat: number;
  lng: number;
}

export interface GpsResult {
  coords: GpsCoordinates | null;
  error?: GeolocationPositionError | null;
  permissionState: PermissionState | 'unknown';
}

export async function checkGeolocationPermission(): Promise<PermissionState | 'unknown'> {
  if (typeof navigator !== 'undefined' && 'permissions' in navigator) {
    try {
      const res = await navigator.permissions.query({ name: 'geolocation' });
      return res.state;
    } catch {
      return 'unknown';
    }
  }
  return 'unknown';
}

export async function requestGpsPermissionExtended(timeoutMs = 8000): Promise<GpsResult> {
  const permState = await checkGeolocationPermission();

  if (typeof window === "undefined" || !("geolocation" in navigator)) {
    return { coords: null, permissionState: permState };
  }

  return new Promise((resolve) => {
    let resolved = false;

    const timer = setTimeout(() => {
      if (!resolved) {
        resolved = true;
        resolve({ coords: null, permissionState: permState });
      }
    }, timeoutMs);

    navigator.geolocation.getCurrentPosition(
      (position) => {
        if (!resolved) {
          resolved = true;
          clearTimeout(timer);
          resolve({
            coords: {
              lat: position.coords.latitude,
              lng: position.coords.longitude,
            },
            permissionState: 'granted',
          });
        }
      },
      async (error) => {
        if (!resolved) {
          resolved = true;
          clearTimeout(timer);
          const currentPerm = await checkGeolocationPermission();
          resolve({
            coords: null,
            error,
            permissionState: currentPerm === 'denied' || error.code === 1 ? 'denied' : currentPerm,
          });
        }
      },
      {
        enableHighAccuracy: true,
        timeout: timeoutMs,
        maximumAge: 10000,
      }
    );
  });
}

export async function requestGpsPermission(timeoutMs = 5000): Promise<GpsCoordinates | null> {
  const res = await requestGpsPermissionExtended(timeoutMs);
  return res.coords;
}
