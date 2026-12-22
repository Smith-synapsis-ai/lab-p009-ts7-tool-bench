enum Label { Ok = "fixture-ok" }
interface Answer { label: Label; value: number }
const a: Answer = { label: Label.Ok, value: 42 };
console.log(`${a.label} ${a.value}`);
