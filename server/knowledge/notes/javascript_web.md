# JavaScript and the web

## Scope, hoisting and closures

var is limited to the function, let and const are limited to the block. const prevents assigning a new value to the variable, but an object behind it can still be changed. Use const by default and let when a value must change.

Hoisting means that declarations are processed before the code runs. A var variable exists from the start of the function with the value undefined. let and const also exist but cannot be used before their line; this period is called the temporal dead zone. Function declarations can be called before their position in the file.

A closure is a function together with the variables of the scope in which it was created. It can still use them after the outer function has finished. This enables private state, for example a counter whose value can be changed only by the returned functions, and functions with preset arguments.

The classic interview question is a loop with var and setTimeout that prints the same final number each time. All callbacks share one variable. With let, each iteration gets its own.

== converts types before comparing, === does not. Use ===. The values false, 0, the empty string, null, undefined and NaN are falsy. The operator ?? uses the fallback only for null and undefined, || uses it for all falsy values.

## The event loop, promises and async/await

JavaScript runs your code in one thread. Long waits are handled by the browser or Node.js, and the result comes back through queues.

The event loop takes a task when the call stack is empty. After each task, all microtasks run before the next task or the next rendering. Promise callbacks are microtasks, setTimeout and clicks are tasks. That is why Promise.resolve().then(...) runs before setTimeout(..., 0). Code that calculates for a long time blocks everything, including clicks; move it into a web worker or split it.

A promise represents a future result and is pending, fulfilled or rejected. async functions always return a promise, and await pauses only this function, not the entire program. Handle errors with try/catch around await.

Two awaits after each other run one after the other. If the operations do not depend on each other, start both and wait with Promise.all, which fails as soon as one fails. Promise.allSettled waits for all and reports each result. Promise.race takes the first one to finish, for example for a timeout.

A common bug is using await inside forEach: forEach does not wait. Use a for...of loop or Promise.all with map.

## this, prototypes and classes

The value of this depends on how a function is called, not where it is written. For obj.method(), this is obj. With a plain call in strict mode it is undefined. With new, it is the new object. call, apply and bind set it explicitly. Arrow functions do not have their own this; they use the one from the surrounding scope. That is why they suit callbacks and not object methods.

A typical bug is passing a method as a callback, such as button.addEventListener("click", user.save). The method loses its object. Use an arrow function or bind.

Every object has a link to a prototype. If a property does not exist on the object, JavaScript searches the prototype, then that object's prototype, until null. Methods are stored once on the prototype and shared by all instances. class is a clearer way of writing this mechanism; extends sets up the prototype chain and super calls the parent.

The spread syntax { ...object } makes a shallow copy: nested objects remain shared. structuredClone makes a deep copy. Arrays offer map, filter and reduce, which return new values, while sort and splice change the array itself.

## How the browser renders a page

The browser parses HTML into the DOM and CSS into the CSSOM, combines them into a render tree, calculates positions (layout or reflow), paints the pixels and puts the layers together (compositing).

A normal script tag stops HTML parsing until the script is loaded and has run. defer loads it in parallel and runs it after parsing, in order. async runs it as soon as it has loaded, in any order, which suits independent scripts such as analytics.

Changing the size or position of elements causes layout and is expensive. Changing a colour causes only painting. transform and opacity can often be handled by compositing alone, so they are best for animations. Reading layout values such as offsetHeight after each write in a loop forces the browser to calculate again and again.

To make pages faster: send less JavaScript through code splitting, compress and size images correctly, load images lazily, cache static files with a hash in the file name, use a content delivery network, and reserve space for images so that the page does not jump. Core Web Vitals measure the loading of the largest content, the reaction to input, and layout shifts. Measure first with the browser's developer tools.

## React: components, state and effects

A React component is a function that returns a description of the user interface. Props come from the parent and are read-only. State belongs to the component, and changing it through its setter triggers a new render. Never change state directly; create a new object or array, because React compares references.

On a render, React compares the new description with the previous one and changes only the necessary parts of the DOM. Lists need stable keys so that React recognises the elements; using the index causes errors when elements are inserted or sorted.

useEffect synchronises a component with something outside, such as a subscription or timer. It runs after rendering when a value in the dependency list has changed. The returned function cleans up. Missing dependencies lead to old values, and setting state without a condition can lead to an endless loop. Do not use an effect for values that can be calculated directly during rendering.

useMemo stores a calculated value, useCallback a function, useRef a value that does not trigger a render. Use them after measuring. Share state by moving it up to the nearest common parent; use context for rarely changing global values such as the theme. Data from the server is best managed by a library such as TanStack Query, which handles caching, loading and errors.

## TypeScript basics

TypeScript adds static types to JavaScript. They are checked before the program runs and removed afterwards, so they do not exist at runtime. Data from outside, such as an API response, must still be validated.

Types are structural: an object fits if it has the required properties, regardless of its name. interface and type are largely interchangeable for objects; interface can be extended by declaring it again, type can also describe unions.

A union such as "idle" | "loading" | "error" describes a fixed set of values. Checking with typeof, in or a common field narrows the type within the branch. A discriminated union, where each variant has its own value in a field such as status, makes impossible states impossible to express, for example data and error at the same time.

any switches off the checks. unknown also accepts everything but forces a check before use, so prefer it. Generics keep the relation between input and output types: function first<T>(items: T[]): T | undefined.

Useful helper types are Partial, Pick, Omit and Record. Switch on strict mode, especially strictNullChecks, which makes a possible null or undefined visible and prevents one of the most frequent runtime errors.
