#include <jni.h>
#include <stddef.h>

static JavaVM *java_vm;
static jclass camera_activity;
static jmethodID open_camera;
static jclass update_activity;
static jmethodID install_update;

JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM *vm, void *reserved)
{
    (void)reserved;
    JNIEnv *env;
    if ((*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_6) != JNI_OK)
        return JNI_ERR;
    jclass local = (*env)->FindClass(env, "org/dailymission/camera/MissionCameraActivity");
    if (!local)
        return JNI_ERR;
    camera_activity = (*env)->NewGlobalRef(env, local);
    (*env)->DeleteLocalRef(env, local);
    if (!camera_activity)
        return JNI_ERR;
    open_camera = (*env)->GetStaticMethodID(env, camera_activity, "open", "(Ljava/lang/String;)V");
    if (!open_camera)
        return JNI_ERR;
    local = (*env)->FindClass(env, "org/dailymission/update/UpdateInstallerActivity");
    if (!local)
        return JNI_ERR;
    update_activity = (*env)->NewGlobalRef(env, local);
    (*env)->DeleteLocalRef(env, local);
    if (!update_activity)
        return JNI_ERR;
    install_update = (*env)->GetStaticMethodID(env, update_activity, "open",
                                               "(Ljava/lang/String;Ljava/lang/String;)V");
    if (!install_update)
        return JNI_ERR;
    java_vm = vm;
    return JNI_VERSION_1_6;
}

JNIEXPORT int daily_mission_install_update(const char *directory, const char *version)
{
    if (!java_vm || !directory || !version)
        return 0;

    JNIEnv *env;
    const jint state = (*java_vm)->GetEnv(java_vm, (void **)&env, JNI_VERSION_1_6);
    const int attached_here = state == JNI_EDETACHED;
    if (attached_here) {
        if ((*java_vm)->AttachCurrentThread(java_vm, &env, NULL) != JNI_OK)
            return 0;
    } else if (state != JNI_OK) {
        return 0;
    }

    jstring path = (*env)->NewStringUTF(env, directory);
    jstring target = path ? (*env)->NewStringUTF(env, version) : NULL;
    if (target)
        (*env)->CallStaticVoidMethod(env, update_activity, install_update, path, target);
    const int failed = !target || (*env)->ExceptionCheck(env);
    if ((*env)->ExceptionCheck(env))
        (*env)->ExceptionClear(env);
    if (target)
        (*env)->DeleteLocalRef(env, target);
    if (path)
        (*env)->DeleteLocalRef(env, path);
    if (attached_here)
        (*java_vm)->DetachCurrentThread(java_vm);
    return !failed;
}

JNIEXPORT int daily_mission_open_camera(const char *directory)
{
    if (!java_vm || !directory)
        return 0;

    JNIEnv *env;
    const jint state = (*java_vm)->GetEnv(java_vm, (void **)&env, JNI_VERSION_1_6);
    const int attached_here = state == JNI_EDETACHED;
    if (attached_here) {
        if ((*java_vm)->AttachCurrentThread(java_vm, &env, NULL) != JNI_OK)
            return 0;
    } else if (state != JNI_OK) {
        return 0;
    }

    jstring path = (*env)->NewStringUTF(env, directory);
    if (path) {
        (*env)->CallStaticVoidMethod(env, camera_activity, open_camera, path);
        (*env)->DeleteLocalRef(env, path);
    }
    const int failed = !path || (*env)->ExceptionCheck(env);
    if ((*env)->ExceptionCheck(env))
        (*env)->ExceptionClear(env);
    if (attached_here)
        (*java_vm)->DetachCurrentThread(java_vm);
    return !failed;
}
