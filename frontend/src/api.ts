/** True when the backend answers its health check. */
export async function isBackendUp(): Promise<boolean> {
  try {
    const response = await fetch('/api/health')
    return response.ok
  } catch {
    return false
  }
}
