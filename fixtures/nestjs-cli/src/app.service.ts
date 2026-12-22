import { Injectable } from '@nestjs/common';

@Injectable()
export class AppService {
  answer(): number {
    return 42;
  }
}
