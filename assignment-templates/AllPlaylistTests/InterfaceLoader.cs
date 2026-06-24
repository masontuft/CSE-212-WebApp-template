using System.Reflection;

public static class InterfaceLoader
{
    public static List<Type> LoadAllImplementationTypes<TInterface>(
        IEnumerable<Assembly> assemblies,
        IEnumerable<string>? excludeNames = null)
    {
        excludeNames ??= Enumerable.Empty<string>();

        // Find all non-abstract classes implementing the interface
        var types = assemblies.SelectMany(a => a.GetTypes())
            .Where(t => typeof(TInterface).IsAssignableFrom(t) &&
                        t.IsClass &&
                        !t.IsAbstract &&
                        !excludeNames.Contains(t.Name));  // exclude by class name

        return types.ToList();
    }
}