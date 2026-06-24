namespace prove_04;

/*
 * CSE212 
 * (c) BYU-Idaho
 * 02-Prove - Problem 2
 * 
 * It is a violation of BYU-Idaho Honor Code to post or share this code with others or 
 * to post it online.  Storage into a personal and private repository (e.g. private
 * GitHub repository, unshared Google Drive folder) is acceptable.
 */
public static class CommonPriority {
    public static void Test() {
        // TODO Problem 2 - Write and run test cases and fix the code to match requirements
        // Example of creating and using the priority queue
        // Test Cases

        // Test 1
        // Scenario: Can I enqueue multiple values? Add ABC & DEF
        // Expected Result: It should display both ABC & DEF with priorities 2 & 3
        Console.WriteLine("Test 1");
        var queue = new PriorityQueue();
        queue.Enqueue("ABC", 2);
        queue.Enqueue("DEF", 3);
        Console.WriteLine(queue);
        // Defect(s) Found: None :)

        Console.WriteLine("---------");

        // Test 2
        // Scenario: Can I dequeue multiple values? Add ABC & DEF, and then remove them
        // Expected Result: It should display both ABC & DEF with priorities 2 & 3
        Console.WriteLine("Test 2");
        queue = new PriorityQueue();
        queue.Enqueue("ABC", 2);
        queue.Enqueue("DEF", 3);
        Console.WriteLine(queue.Dequeue());
        Console.WriteLine(queue.Dequeue());
        // Defect(s) Found: The item is not removed from the queue after it is dequeued
        Console.WriteLine("---------");

        // Test 3
        // Scenario: Can I enqueue multiple values with some value having the same
        //           priority and dequeue them to ensure that items with the same
        //           priority follow the FIFO order?
        // Expected Result: It should display 1000, 600, 700, 900, 800, 500
        Console.WriteLine("Test 3");
        queue = new PriorityQueue();
        queue.Enqueue("500", 8);
        queue.Enqueue("600", 15);
        queue.Enqueue("700", 15);
        queue.Enqueue("800", 10);
        queue.Enqueue("900", 15);
        queue.Enqueue("1000", 30);
        Console.WriteLine(queue.Dequeue());
        Console.WriteLine(queue.Dequeue());
        Console.WriteLine(queue.Dequeue());
        Console.WriteLine(queue.Dequeue());
        Console.WriteLine(queue.Dequeue());
        Console.WriteLine(queue.Dequeue());

        // Defect(s) Found: 2 defects:
        //                  1) The dequeue function did not cover the last index
        //                  2) The comparison of priority in the dequeue function should be > 
        //                  instead of >= to ensure that the first value with the higher
        //                  priority is selected.

        Console.WriteLine("---------");

        // Test 4
        // Scenario: Can I dequeue from an empty queue?
        // Expected Result: It should display an error message.
        Console.WriteLine("Test 4");
        queue = new PriorityQueue();
        queue.Dequeue();

        // Defect(s) Found: None :)

    }
}