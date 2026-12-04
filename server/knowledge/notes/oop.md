# Object-oriented programming

## Classes, objects and the four pillars

A class describes data and behaviour; an object is a concrete instance with its own values. A constructor puts a new object into a valid state.

Encapsulation keeps data and the code that changes it together and hides the internals. A bank account offers deposit and withdraw instead of a public balance, so the rule "never below zero" is checked in one place.

Abstraction shows what something does and hides how. A payment interface has a method pay; the caller does not know whether a card or a bank transfer is behind it.

Inheritance lets a class take over and extend the behaviour of another one. It expresses "is a": a savings account is an account.

Polymorphism lets the same call behave differently depending on the actual object. A list of shapes can be asked for its areas, and circle and square each calculate it in their own way.

Encapsulation and abstraction are often confused. Encapsulation is about protecting the state, abstraction is about offering a simple view. In an interview, explain each pillar with one example from your own project instead of only definitions.

## Overloading, overriding and dynamic dispatch

Overloading means several methods with the same name but different parameters in one class. The compiler chooses the method by the argument types, so this is compile-time polymorphism. Java and C++ support it. Python does not: a later definition replaces the earlier one, and default arguments are used instead.

Overriding means a subclass provides its own version of an inherited method with the same signature. At runtime the version of the actual object is called, not the one of the variable's declared type. This is runtime polymorphism through dynamic dispatch. In C++, the method must be declared virtual for this; in Java, instance methods are virtual unless they are final, static or private.

Example: the variable has the type Animal but refers to a Dog. Calling speak runs the method of Dog.

C++ implements this with a table of function pointers per class, the vtable. A base class that is used polymorphically needs a virtual destructor; otherwise deleting through a base pointer does not run the destructor of the subclass correctly.

Static methods belong to the class and are not overridden but hidden. An overriding method in Java may return a more specific type and must not be less accessible.

## Abstract classes and interfaces

An interface is a contract: it lists what a class can do. An abstract class is an incomplete base class: it can contain state, constructors and finished methods, together with abstract methods that subclasses must provide. Neither can be instantiated directly.

In Java, a class can implement several interfaces but extend only one class. Since Java 8, interfaces can contain default methods with code, but still no instance fields. In Python, the abc module offers abstract base classes, and protocols describe a structure that a class fulfils without inheriting from it. C++ uses classes with pure virtual functions.

Use an interface when unrelated classes share an ability, such as being comparable or exportable, or when an implementation should be replaceable, for example a real and a fake payment service in tests. Use an abstract class when closely related classes share code and state and differ only in certain steps.

Depending on interfaces instead of concrete classes makes code easier to test and extend. Do not create an interface for every class, though: if there is only one implementation and no test needs another, it only adds an extra step for the reader.

## Composition over inheritance

Inheritance is a strong connection. The subclass depends on the internals of the base class, so a change there can break it, which is called the fragile base class problem. Deep hierarchies are hard to understand. Inheritance is also fixed when the program is written.

Composition builds an object from other objects. It expresses "has a": a car has an engine. Parts can be exchanged, tested separately and combined freely.

Example: a notification can be sent by email, SMS or push and may be urgent or scheduled. With inheritance you need a class for each combination. With composition, a notification receives a sender and a schedule as parts.

Use inheritance only if the subclass really is a special form of the base class and can replace it everywhere. The classic trap is a square that inherits from a rectangle: setting the width must also change the height, which surprises code written for rectangles.

Multiple inheritance can cause the diamond problem: two parents share a grandparent and it is unclear which version of a method counts. Java avoids it by allowing only one base class. Python resolves it with the method resolution order, and C++ offers virtual inheritance.

## SOLID principles

Single responsibility: a class should have one reason to change. A report class that calculates, formats and emails changes for three reasons; split it.

Open/closed: code should be open for extension but closed for modification. Instead of a growing chain of if statements for each payment type, add a new class that fulfils the payment interface.

Liskov substitution: an object of a subclass must work wherever the base class is expected, without surprises. A penguin that throws an error in fly violates this if birds are expected to fly.

Interface segregation: several small interfaces are better than one large one, so that classes do not implement methods they do not need.

Dependency inversion: high-level code depends on abstractions, not on concrete details. An order service receives a repository instead of creating a MySQL connection itself. Passing it in from outside is called dependency injection and makes testing with a fake simple.

These are guidelines and not laws. Applying all of them to a small script creates many tiny classes and makes it harder to read. In an interview, name one situation where a principle helped and one where you decided against it.

## Common design patterns

Patterns are proven solutions with a name, which makes talking about designs easier.

Singleton ensures that a class has only one instance, for example for configuration. It is often criticised, because it is a hidden global state and makes tests depend on each other. Passing a single shared object is usually better.

Factory moves the decision which class to create into one place. The caller asks for a parser for "pdf" and gets the right object.

Strategy puts interchangeable algorithms behind one interface, for example different shipping cost calculations that are chosen at runtime.

Observer lets objects subscribe to events of another object, as in user interfaces or when several parts react to a new order.

Adapter translates one interface into another, for example to use an external library behind your own interface. Decorator wraps an object and adds behaviour such as logging or caching without changing the class.

Builder creates complex objects step by step and avoids constructors with ten parameters. Use a pattern when you have the problem it solves. Adding patterns in advance is a typical beginner mistake.
