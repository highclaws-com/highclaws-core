import SHA256 from 'crypto-js/sha256'
import { createAvatar } from '@dicebear/core'
import * as pixelArt from '@dicebear/pixel-art'

// Avatar props for an agent name: 'Researcher' -> { image: 'data:image/svg+xml;...' },
// '' -> { icon: 'pi pi-user' }.
export const avatarProps = (name) => {
  const normalized = name?.trim().toLowerCase()
  if (!normalized) return { icon: 'pi pi-user' }
  return { image: createAvatar(pixelArt, { seed: SHA256(normalized).toString() }).toDataUri() }
}
