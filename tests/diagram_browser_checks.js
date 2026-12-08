/* Layout assertions for generated test pages only; no script ships in the diagrams. */
const svg = document.querySelector('main > svg');
const texts = [...svg.querySelectorAll('text')].filter(element =>
  getComputedStyle(element).visibility !== 'hidden' &&
  element.getBoundingClientRect().bottom <= svg.getBoundingClientRect().bottom);
const collisions = [];
for (let i=0; i<texts.length; i++) for (let j=i+1; j<texts.length; j++) {
  const a=texts[i].getBoundingClientRect(), b=texts[j].getBoundingClientRect();
  const width=Math.min(a.right,b.right)-Math.max(a.left,b.left);
  const height=Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top);
  if (width>1 && height>2) collisions.push([texts[i].textContent,texts[j].textContent]);
}
if (collisions.length) throw Error('Text collisions: '+JSON.stringify(collisions));
if (document.documentElement.scrollWidth > innerWidth) throw Error('Horizontal page overflow');
console.log('Browser:', navigator.userAgent);
console.log('PASS: visible text boxes do not overlap; no horizontal overflow');
