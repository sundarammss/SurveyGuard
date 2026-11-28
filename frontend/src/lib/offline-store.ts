// Only static application assets enter the service-worker cache. Survey packs,
// drafts and pending interviews live here, partitioned by authenticated user ID.
export async function record<T>(key: string): Promise<T | undefined> {
  return transact<T | undefined>('readonly', store => store.get(key))
}
export async function saveRecord(key: string, value: unknown): Promise<void> {
  await transact('readwrite', store => store.put(value, key))
}
export async function saveIfAbsent(key: string, value: unknown): Promise<void> {
  // The read and insert share one transaction, preventing two tabs from
  // replacing the body of the same interview before it has been acknowledged.
  await transact('readwrite', store => {
    const request = store.get(key)
    request.onsuccess = () => { if (request.result === undefined) store.add(value, key) }
    return request
  })
}
export async function removeRecord(key: string): Promise<void> {
  await transact('readwrite', store => store.delete(key))
}
export async function records<T>(prefix: string): Promise<T[]> {
  return transact<T[]>('readonly', store => store.getAll(IDBKeyRange.bound(prefix, prefix + '\uffff')))
}
function transact<T>(mode: IDBTransactionMode, operation: (store: IDBObjectStore) => IDBRequest): Promise<T> {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open('surveyguard-offline', 1)
    opening.onupgradeneeded = () => opening.result.createObjectStore('records')
    opening.onerror = () => reject(opening.error)
    opening.onblocked = () => reject(new Error('Close other SurveyGuard tabs and try again.'))
    opening.onsuccess = () => {
      const db = opening.result
      const tx = db.transaction('records', mode)
      const request = operation(tx.objectStore('records'))
      tx.oncomplete = () => { db.close(); resolve(request.result as T) }
      tx.onabort = tx.onerror = () => { db.close(); reject(tx.error || new Error('Could not save data on this device.')) }
    }
  })
}
