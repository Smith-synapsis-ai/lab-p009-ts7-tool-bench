import { Component } from '@angular/core';

@Component({
  selector: 'app-root',
  template: `<h1>{{ title }}</h1>@if (count > 1) { <p>{{ count }} items</p> }`,
})
export class AppComponent {
  title = 'fixture';
  count: number = 42;
}
