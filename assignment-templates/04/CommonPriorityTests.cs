using NUnit.Framework;
using prove_04;

public class CommonPriorityTests
{
    [Test]
    public void TestCommonPriority1()
    {
        // Test 1
        // Scenario: Add 2 values and make sure they get there and then remove them in the right order
        // Expected Result: DEF, ABC

        var priorityQueue = new PriorityQueue();
        priorityQueue.Enqueue("ABC", 2);
        priorityQueue.Enqueue("DEF", 3);
        List<string> results = [];
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        
        Assert.That(results, Is.EqualTo( (string[]) ["DEF", "ABC"]));
    }

    [Test]
    public void TestCommonPriority2()
    {
        // Test 2
        // Scenario: Add multiple items of the same priority
        // Expected Result: Should show up in priority then by order added
        var priorityQueue = new PriorityQueue();
        priorityQueue.Enqueue("500", 8);
        priorityQueue.Enqueue("600", 15);
        priorityQueue.Enqueue("700", 15);
        priorityQueue.Enqueue("800", 10);
        priorityQueue.Enqueue("900", 15);
        priorityQueue.Enqueue("1000", 30);
        List<string> results = [];
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        
        Assert.That(results, Is.EqualTo(
            (string[]) ["1000", "600", "700", "900", "800", "500"]));
    }

    [Test]
    public void TestCommonPriority1Backward()
    {
        // Test 1
        // Scenario: Add 2 values and make sure they get there and then remove them in the right order
        // Expected Result: DEF, ABC

        var priorityQueue = new PriorityQueue();
        priorityQueue.Enqueue("ABC", 2);
        priorityQueue.Enqueue("DEF", 3);
        List<string> results = [];
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        
        Assert.That(results, Is.EqualTo( (string[]) ["ABC", "DEF"]));
    }

    [Test]
    public void TestCommonPriority2Backward()
    {
        // Test 2
        // Scenario: Add multiple items of the same priority
        // Expected Result: Should show up in priority then by order added
        var priorityQueue = new PriorityQueue();
        priorityQueue.Enqueue("500", 8);
        priorityQueue.Enqueue("600", 15);
        priorityQueue.Enqueue("700", 15);
        priorityQueue.Enqueue("800", 10);
        priorityQueue.Enqueue("900", 15);
        priorityQueue.Enqueue("1000", 30);
        List<string> results = [];
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        results.Add(priorityQueue.Dequeue());
        
        Assert.That(results, Is.EqualTo(
            (string[]) ["500", "800", "600", "700", "900", "1000"]));
    }

    [Test]
    public void TestCommonPriority3()
    {
        // Test 3
        // Scenario: 
        // Expected Result: 
        var priorityQueue = new PriorityQueue(); // Example of creating and using the priority queue
        Assert.That(priorityQueue.Dequeue(), Is.Null);
    }
}
