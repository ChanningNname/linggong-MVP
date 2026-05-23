import type { UserDTO } from "./types"
import axios from "axios"

export async function fetchUser(id: string): Promise<UserDTO> {
  return request<UserDTO>(`/users/${id}`)
}

const formatUser = (user: UserDTO): string => user.id
