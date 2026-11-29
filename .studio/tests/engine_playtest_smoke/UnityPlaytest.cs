using System.Globalization;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

// Copied into a disposable project's Assets/Editor. Fixed PhysX steps in the editor, not Play mode.
public static class UnityPlaytest
{
    const float Speed = 3f, Jump = 5f, Step = 1f / 60f;
    const int Settle = 30, Walk = 120, Air = 90;

    public static void Run()
    {
        var code = 0;
        try
        {
            Physics.simulationMode = SimulationMode.Script;
            Physics.gravity = new Vector3(0f, -10f, 0f);
            for (var repeat = 1; repeat <= 2; repeat++)
                foreach (var scenario in new[] { "wall", "open" })
                    Observe(scenario, repeat);
        }
        catch (System.Exception error)
        {
            Debug.LogException(error);
            code = 1;
        }
        EditorApplication.Exit(code);
    }

    static GameObject Box(Vector3 size, Vector3 at)
    {
        var box = GameObject.CreatePrimitive(PrimitiveType.Cube);
        box.transform.localScale = size;
        box.transform.position = at;
        return box;
    }

    static void Observe(string scenario, int repeat)
    {
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        Box(new Vector3(40f, 1f, 4f), new Vector3(0f, -0.5f, 0f));
        if (scenario == "wall") Box(new Vector3(1f, 4f, 4f), new Vector3(3.5f, 2f, 0f));
        var body = Box(Vector3.one, new Vector3(0f, 0.5f, 0f)).AddComponent<Rigidbody>();
        body.constraints = RigidbodyConstraints.FreezeRotation | RigidbodyConstraints.FreezePositionZ;
        body.collisionDetectionMode = CollisionDetectionMode.Continuous;
        // Velocity is the whole movement model here, so floor friction must not eat part of it.
        body.GetComponent<Collider>().material = new PhysicsMaterial
        {
            dynamicFriction = 0f, staticFriction = 0f, frictionCombine = PhysicsMaterialCombine.Minimum
        };
        Physics.SyncTransforms();

        float rest = 0f, walked = 0f, peak = 0f;
        for (var tick = 0; tick < Settle + Walk + Air; tick++)
        {
            if (tick == Settle) rest = body.position.y;
            if (tick == Settle + Walk) { walked = body.position.x; peak = body.position.y; }
            var velocity = body.linearVelocity;
            // The "held input" is a flag read by this script; batch mode has no input devices.
            velocity.x = tick >= Settle && tick < Settle + Walk ? Speed : 0f;
            if (tick == Settle + Walk) velocity.y = Jump;
            body.linearVelocity = velocity;
            Physics.Simulate(Step);
            if (tick >= Settle + Walk) peak = Mathf.Max(peak, body.position.y);
        }
        Debug.Log(string.Format(CultureInfo.InvariantCulture,
            "PLAYTEST {{\"scenario\":\"{0}\",\"repeat\":{1},\"rest_y\":{2:F4},\"walk_x\":{3:F4},"
            + "\"peak_y\":{4:F4},\"final_y\":{5:F4},\"ticks\":{6}}}",
            scenario, repeat, rest, walked, peak, body.position.y, Settle + Walk + Air));
    }
}
