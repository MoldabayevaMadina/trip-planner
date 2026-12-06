import { api } from '../api'

/** Sign up, log in, log out and the current user's account. */
export const authService = {
  /** → { access, refresh } */
  login: (username, password) =>
    api('/auth/login/', { method: 'POST', body: { username, password }, auth: false }),

  /** → { user, access, refresh } */
  register: ({ username, email, password }) =>
    api('/auth/register/', { method: 'POST', body: { username, email, password }, auth: false }),

  /** The refresh token goes to the server's blacklist: it can't be used again. */
  logout: (refresh) => api('/auth/logout/', { method: 'POST', body: { refresh } }),

  me: () => api('/auth/me/'),

  /** { username?, email?, profile?: { home_city?, bio? } } */
  updateMe: (data) => api('/auth/me/', { method: 'PATCH', body: data }),

  changePassword: (oldPassword, newPassword) =>
    api('/auth/change-password/', {
      method: 'POST', body: { old_password: oldPassword, new_password: newPassword },
    }),
}