// A character walks under movement input and jumps once, in a transient world ticked at 60 Hz.

#include "PlaytestCommandlet.h"

#include "Components/BoxComponent.h"
#include "Components/CapsuleComponent.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/WorldSettings.h"
#include "Modules/ModuleManager.h"

IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, Smoke, "Smoke");

namespace
{
    constexpr float Step = 1.f / 60.f;
    constexpr int32 Settle = 30, Walk = 120, Air = 90;

    // Centre and size in metres, with Y up as in the shared scenario; Unreal is centimetres, Z up.
    void SpawnBox(UWorld* World, FVector Centre, FVector Size)
    {
        AActor* Actor = World->SpawnActor<AActor>();
        UBoxComponent* Box = NewObject<UBoxComponent>(Actor);
        Box->SetBoxExtent(Size * 50.0);
        Box->SetCollisionProfileName(TEXT("BlockAll"));
        Actor->SetRootComponent(Box);
        Box->SetWorldLocation(Centre * 100.0);
        Box->RegisterComponent();
    }

    bool Observe(const TCHAR* Scenario, int32 Repeat)
    {
        UWorld* World = UWorld::CreateWorld(EWorldType::Game, false);
        FWorldContext& Context = GEngine->CreateNewWorldContext(EWorldType::Game);
        Context.SetCurrentWorld(World);
        World->InitializeActorsForPlay(FURL());
        World->BeginPlay();
        World->GetWorldSettings()->NotifyBeginPlay();

        SpawnBox(World, FVector(0, 0, -0.5), FVector(40, 4, 1));
        if (FCString::Strcmp(Scenario, TEXT("wall")) == 0)
        {
            SpawnBox(World, FVector(3.5, 0, 2), FVector(1, 4, 4));
        }
        ACharacter* Hero = World->SpawnActor<ACharacter>(FVector(0, 0, 55), FRotator::ZeroRotator);
        bool bOk = Hero != nullptr;
        if (bOk)
        {
            Hero->GetCapsuleComponent()->SetCapsuleSize(50.f, 50.f);
            UCharacterMovementComponent* Movement = Hero->GetCharacterMovement();
            Movement->bRunPhysicsWithNoController = true;
            Movement->MaxWalkSpeed = 300.f;
            Movement->MaxAcceleration = 100000.f;
            Movement->BrakingDecelerationWalking = 100000.f;
            Movement->GravityScale = 1000.f / 980.f;
            Movement->JumpZVelocity = 500.f;
            Movement->SetMovementMode(MOVE_Falling);
            if (!Hero->HasActorBegunPlay())
            {
                Hero->DispatchBeginPlay();
            }

            double Rest = 0, Walked = 0, Peak = 0;
            for (int32 Tick = 0; Tick < Settle + Walk + Air; ++Tick)
            {
                if (Tick == Settle)
                {
                    Rest = Hero->GetActorLocation().Z / 100;
                }
                if (Tick >= Settle && Tick < Settle + Walk)
                {
                    Hero->AddMovementInput(FVector::ForwardVector, 1.f);
                }
                if (Tick == Settle + Walk)
                {
                    Walked = Hero->GetActorLocation().X / 100;
                    Peak = Hero->GetActorLocation().Z / 100;
                    Hero->Jump();
                }
                ++GFrameCounter;
                World->Tick(LEVELTICK_All, Step);
                if (Tick >= Settle + Walk)
                {
                    Peak = FMath::Max(Peak, Hero->GetActorLocation().Z / 100);
                }
            }
            UE_LOG(LogTemp, Display,
                TEXT("PLAYTEST {\"scenario\":\"%s\",\"repeat\":%d,\"rest_y\":%.4f,\"walk_x\":%.4f,")
                TEXT("\"peak_y\":%.4f,\"final_y\":%.4f,\"ticks\":%d}"),
                Scenario, Repeat, Rest, Walked, Peak, Hero->GetActorLocation().Z / 100, Settle + Walk + Air);
        }
        GEngine->DestroyWorldContext(World);
        World->DestroyWorld(false);
        return bOk;
    }
}

UPlaytestCommandlet::UPlaytestCommandlet()
{
    LogToConsole = true;
    // Exit with Main's result; startup errors from disabled plugins would otherwise replace it with 1.
    UseCommandletResultAsExitCode = true;
}

int32 UPlaytestCommandlet::Main(const FString& Params)
{
    bool bOk = true;
    for (int32 Repeat = 1; Repeat <= 2; ++Repeat)
    {
        bOk &= Observe(TEXT("wall"), Repeat);
        bOk &= Observe(TEXT("open"), Repeat);
    }
    return bOk ? 0 : 1;
}
