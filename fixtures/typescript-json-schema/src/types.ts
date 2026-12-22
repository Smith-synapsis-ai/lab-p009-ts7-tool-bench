export interface User {
  id: number;
  /** Contact address. */
  email?: string;
  role: 'admin' | 'reader';
}
