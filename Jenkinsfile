pipeline {
  agent any

  triggers {
    githubPush()
  }

  stages {
    stage('Hello') {
      steps {
        echo "Build déclenché par un push sur GitHub, commit : ${env.GIT_COMMIT}"
      }
    }
  }
}
