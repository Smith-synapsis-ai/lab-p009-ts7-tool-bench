import { Component } from "@angular/core";

@Component({
  selector: "fixture-answer",
  template: `<p>{{ title }}</p>@if (count > 1) { <p>{{ count }} items</p> }`,
})
export class AnswerComponent {
  title = "fixture";
  count: number = 42;
}
