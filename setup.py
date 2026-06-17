from setuptools import setup, find_packages

setup(
    name="pycraft-lint",
    version="0.1.0",
    description="A minimal static analyzer for Python code using pure ast.",
    packages=find_packages(exclude=("tests", "tests.*")),
    python_requires=">=3.8",
    install_requires=[
        "click",
        "rich",
    ],
    extras_require={
        "dev": [
            "pytest",
        ],
    },
    entry_points={
        "console_scripts": [
            "pycraft-lint=pycraft_lint.cli:main",
        ],
    },
)
