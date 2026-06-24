using System.Diagnostics;
using NUnit.Framework;

public class TeacherTests
{
    [Test]
    public void TestTeacher1PriorityInOrder()
    {
        var priorityQueue = new PriorityQueue();
        // Test 2
        // Scenario: The heap contains only objects of the same priority
        // Expected Result: should be dequeued in order first to fifth (FIFO)
        priorityQueue.Enqueue("first", 10);
        priorityQueue.Enqueue("second", 10);
        priorityQueue.Enqueue("third", 10);
        priorityQueue.Enqueue("fourth", 10);
        priorityQueue.Enqueue("fifth", 10);

        Assert.That(priorityQueue.Dequeue(), Is.EqualTo("first"));
        Assert.That(priorityQueue.Dequeue(), Is.EqualTo("second"));
        Assert.That(priorityQueue.Dequeue(), Is.EqualTo("third"));
        Assert.That(priorityQueue.Dequeue(), Is.EqualTo("fourth"));
        Assert.That(priorityQueue.Dequeue(), Is.EqualTo("fifth"));
    }


    [Test]
    public void TestTeacher2PriorityMixed()
    {
        var priorityQueue = new PriorityQueue();
        // Test 2
        // Scenario: The heap enqueues an item of lower priority before adding more items of the same priority
        // Expected Result: the lowest priority should be dequeued last. All others need to maintain FIFO
        priorityQueue.Enqueue("first", 10);
        priorityQueue.Enqueue("second", 10);
        priorityQueue.Enqueue("fifth", 0);
        priorityQueue.Enqueue("third", 10);
        priorityQueue.Enqueue("fourth", 10);

        Assert.That(priorityQueue.Dequeue(), Is.EqualTo("first"));
        Assert.That(priorityQueue.Dequeue(), Is.EqualTo("second"));
        Assert.That(priorityQueue.Dequeue(), Is.EqualTo("third"));
        Assert.That(priorityQueue.Dequeue(), Is.EqualTo("fourth"));
        Assert.That(priorityQueue.Dequeue(), Is.EqualTo("fifth"));
    }
    
    [Test, Timeout(1000)]
    public void TestTeacher3PriorityPerformance()
    {
        var priorityQueue = new PriorityQueue();
        var times = 1000;
        var multiples = 30;
        
        // Test 3
        // Scenario: The heap enqueues an item of lower priority before adding more items of the same priority
        // Expected Result: the lowest priority should be dequeued last. All others need to maintain FIFO
        var timer = Stopwatch.StartNew();
        for (int i = 0; i < times; i++)
        {
            priorityQueue.Enqueue($"{i}", 10);
        }
        for (int i = 0; i < times; i++)
        {
            priorityQueue.Dequeue();
        }

        var baseline = timer.ElapsedTicks;
        timer = Stopwatch.StartNew();
        for (int i = 0; i < times * multiples; i++)
        {
            priorityQueue.Enqueue($"{i}", 10);
        }
        for (int i = 0; i < times * multiples; i++)
        {
            priorityQueue.Dequeue();
        }

        var tripled = timer.ElapsedTicks;
        Console.WriteLine($"tripled / baseline: {tripled / baseline} < {multiples * 2}");
        Assert.That(tripled / baseline, Is.LessThan(multiples * 2));
    }

    [Test]
    public void TestTeacher4PhoneSwitchOrder()
    {
        // Test 3
        // Scenario: If the queue has 2 phone calls in it already, will a 911 call be put in the
        //           front of the list
        // Expected Result: The 911 call should be connected first then followed by the other 2
        //                  from first to last
        var phoneSwitch = new PhoneSwitch(5);
        phoneSwitch.RequestCall("555-1234");
        phoneSwitch.RequestCall("555-2468");
        phoneSwitch.RequestCall("911");
        phoneSwitch.ProcessNextCall();
        phoneSwitch.ProcessNextCall();
        phoneSwitch.ProcessNextCall();
        Assert.That(phoneSwitch.LogEntries, Has.Count.EqualTo(3));
        string[] expected =
        [
            "Call connected for 911",
            "Call connected for 555-1234",
            "Call connected for 555-2468"
        ];
        Assert.That(phoneSwitch.LogEntries, Is.EqualTo(expected));
    }

    [Test, Timeout(1000)]
    public void TestTeacher5PhoneSwitchPerformance()
    {
        // Test 5
        // Scenario: Check performance by tripling data and expecting less than triple time
        var phoneSwitch = new PhoneSwitch(5000);
        var times = 1000;
        var multiples = 30;
        var timer = Stopwatch.StartNew();
        for (int i = 0; i < times; i++)
        {
            phoneSwitch.RequestCall($"555-{i}");
        }
        for (int i = 0; i < times; i++)
        {
            phoneSwitch.ProcessNextCall();
        }

        var baseline = timer.ElapsedTicks;
        timer = Stopwatch.StartNew();
        for (int i = 0; i < times * multiples; i++)
        {
            phoneSwitch.RequestCall($"555-{i}");
        }
        for (int i = 0; i < times * multiples; i++)
        {
            phoneSwitch.ProcessNextCall();
        }

        var tripled = timer.ElapsedTicks;
        Console.WriteLine($"tripled / baseline: {tripled / baseline} < {multiples * 2}");
        Assert.That(tripled / baseline, Is.LessThan(multiples * 2));
    }
}
