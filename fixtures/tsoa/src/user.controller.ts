import { Controller, Get, Path, Route } from 'tsoa';

export interface User {
  id: number;
  email?: string;
}

@Route('users')
export class UserController extends Controller {
  @Get('{id}')
  public async getUser(@Path() id: number): Promise<User> {
    return { id };
  }
}
