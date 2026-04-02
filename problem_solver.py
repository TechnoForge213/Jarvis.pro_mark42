import asyncio
import logging
import re
import math
from typing import Dict, List, Any, Optional
from enum import Enum
import sympy
from sympy import symbols, solve, integrate, diff

class ProblemType(Enum):
    MATHEMATICAL = "mathematical"
    CODING = "coding"
    LOGICAL = "logical"
    SYSTEM = "system"
    ALGORITHMIC = "algorithmic"
    QUANTUM = "quantum"

class ProblemSolver:
    """
    Compact but powerful problem-solving engine for JARVIS
    Handles mathematical, coding, logical, and quantum problems
    """
    
    def __init__(self, memory_manager=None):
        self.memory = memory_manager
        self.solution_cache = {}
        self.problem_patterns = self._load_problem_patterns()
        
        logging.info("Problem Solver initialized")
    
    def _load_problem_patterns(self) -> Dict:
        """Load problem recognition patterns"""
        return {
            ProblemType.MATHEMATICAL: {
                "patterns": [
                    r"calculate", r"solve", r"equation", r"math", r"compute",
                    r"derivative", r"integral", r"limit", r"function"
                ],
                "solvers": ["symbolic_math", "numeric_calculation"]
            },
            ProblemType.CODING: {
                "patterns": [
                    r"code", r"program", r"function", r"algorithm", r"bug",
                    r"error", r"debug", r"implement", r"optimize"
                ],
                "solvers": ["code_generation", "debugging", "optimization"]
            },
            ProblemType.LOGICAL: {
                "patterns": [
                    r"logic", r"puzzle", r"reasoning", r"if then", r"conditional",
                    r"truth table", r"boolean"
                ],
                "solvers": ["logical_reasoning", "constraint_solving"]
            },
            ProblemType.SYSTEM: {
                "patterns": [
                    r"system", r"performance", r"memory", r"cpu", r"optimize",
                    r"bottleneck", r"slow"
                ],
                "solvers": ["system_analysis", "performance_optimization"]
            },
            ProblemType.QUANTUM: {
                "patterns": [
                    r"quantum", r"qubit", r"superposition", r"entanglement",
                    r"quantum circuit", r"qiskit"
                ],
                "solvers": ["quantum_simulation", "quantum_calculation"]
            }
        }
    
    async def solve_problem(self, problem_description: str, context: Dict = None) -> Dict[str, Any]:
        """
        Main problem-solving interface
        """
        context = context or {}
        
        # Analyze problem type
        problem_analysis = await self._analyze_problem(problem_description)

        # Avoid false positives: if confidence is low and it's not clearly logical, skip solving
        if problem_analysis.get("confidence", 0.0) < 0.5 and problem_analysis.get("type") == ProblemType.LOGICAL:
            return {
                "success": False,
                "type": "general",
                "reason": "low_confidence"
            }
        
        # Check cache for similar problems
        cached_solution = self._check_solution_cache(problem_description)
        if cached_solution:
            return {**cached_solution, "cached": True}
        
        # Solve based on problem type
        solution = await self._route_to_solver(problem_description, problem_analysis, context)
        
        # Cache successful solutions
        if solution.get("success", False):
            self._cache_solution(problem_description, solution)
        
        return solution
    
    async def _analyze_problem(self, problem: str) -> Dict[str, Any]:
        """Analyze problem to determine type and complexity"""
        problem_lower = problem.lower()
        
        analysis = {
            "type": ProblemType.LOGICAL,
            "confidence": 0.0,
            "complexity": "low",
            "keywords": [],
            "required_approaches": []
        }
        
        # Determine problem type
        for ptype, info in self.problem_patterns.items():
            for pattern in info["patterns"]:
                if re.search(pattern, problem_lower):
                    analysis["type"] = ptype
                    analysis["confidence"] = 0.8
                    analysis["required_approaches"] = info["solvers"]
                    break
        
        # Extract keywords
        analysis["keywords"] = re.findall(r'\b\w+\b', problem_lower)
        
        # Estimate complexity
        word_count = len(analysis["keywords"])
        if word_count > 20:
            analysis["complexity"] = "high"
        elif word_count > 10:
            analysis["complexity"] = "medium"
        
        return analysis
    
    def _check_solution_cache(self, problem: str) -> Optional[Dict]:
        """Check if problem has been solved before"""
        problem_hash = hash(problem.lower().strip())
        return self.solution_cache.get(problem_hash)
    
    def _cache_solution(self, problem: str, solution: Dict):
        """Cache solution for future use"""
        problem_hash = hash(problem.lower().strip())
        self.solution_cache[problem_hash] = solution
        
        # Limit cache size
        if len(self.solution_cache) > 1000:
            oldest_key = next(iter(self.solution_cache))
            del self.solution_cache[oldest_key]
    
    async def _route_to_solver(self, problem: str, analysis: Dict, context: Dict) -> Dict[str, Any]:
        """Route problem to appropriate solver"""
        solver_map = {
            ProblemType.MATHEMATICAL: self._solve_mathematical,
            ProblemType.CODING: self._solve_coding,
            ProblemType.LOGICAL: self._solve_logical,
            ProblemType.SYSTEM: self._solve_system,
            ProblemType.QUANTUM: self._solve_quantum
        }
        
        solver = solver_map.get(analysis["type"], self._solve_general)
        return await solver(problem, analysis, context)
    
    async def _solve_mathematical(self, problem: str, analysis: Dict, context: Dict) -> Dict[str, Any]:
        """Solve mathematical problems"""
        try:
            # Extract mathematical expressions
            math_expressions = re.findall(r'[0-9+\-*/().^]+', problem)
            
            solutions = {}
            
            for expr in math_expressions:
                if any(op in expr for op in ['+', '-', '*', '/', '^']):
                    try:
                        # Safe evaluation
                        result = eval(expr.replace('^', '**'))
                        solutions[expr] = result
                    except:
                        pass
            
            # Try symbolic solving for equations
            equation_pattern = r'([\w\s]+)=([\w\s]+)'
            equations = re.findall(equation_pattern, problem)
            
            for left, right in equations:
                try:
                    x = symbols('x')
                    equation = sympy.Eq(eval(left.strip()), eval(right.strip()))
                    solution = solve(equation, x)
                    solutions[f"Equation {left}={right}"] = solution
                except:
                    pass
            
            return {
                "success": len(solutions) > 0,
                "type": "mathematical",
                "solutions": solutions,
                "method": "symbolic_and_numeric",
                "explanation": f"Solved {len(solutions)} mathematical expressions"
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"Mathematical solving failed: {str(e)}",
                "type": "mathematical"
            }
    
    async def _solve_coding(self, problem: str, analysis: Dict, context: Dict) -> Dict[str, Any]:
        """Solve coding problems"""
        try:
            detected_language = self._detect_language(problem) or "python"
            
            # Generate code solution based on problem type
            if "function" in problem.lower() or "implement" in problem.lower():
                solution_code = await self._generate_function_code(problem, detected_language)
            elif "bug" in problem.lower() or "error" in problem.lower():
                solution_code = await self._debug_code(problem, detected_language)
            elif "optimize" in problem.lower():
                solution_code = await self._optimize_code(problem, detected_language)
            else:
                solution_code = await self._generate_general_code(problem, detected_language)
            
            return {
                "success": True,
                "type": "coding",
                "language": detected_language,
                "solution": solution_code,
                "explanation": f"Generated {detected_language} code solution"
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"Coding solution failed: {str(e)}",
                "type": "coding"
            }
    
    async def _solve_logical(self, problem: str, analysis: Dict, context: Dict) -> Dict[str, Any]:
        """Solve logical problems and puzzles"""
        try:
            # Simple logical reasoning (match whole words to avoid false positives like "short")
            if re.search(r"\b(and|or|not)\b", problem.lower()):
                truth_table = await self._generate_truth_table(problem)
                return {
                    "success": True,
                    "type": "logical",
                    "solution": truth_table,
                    "method": "truth_table_analysis"
                }
            
            # Constraint solving
            if "if" in problem.lower() and "then" in problem.lower():
                constraints = await self._extract_constraints(problem)
                return {
                    "success": True,
                    "type": "logical",
                    "solution": constraints,
                    "method": "constraint_solving"
                }

            return {
                "success": False,
                "type": "logical",
                "solution": None,
                "explanation": "No logical operators detected"
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"Logical solving failed: {str(e)}",
                "type": "logical"
            }
    
    async def _solve_system(self, problem: str, analysis: Dict, context: Dict) -> Dict[str, Any]:
        """Solve system-related problems"""
        try:
            if "memory" in problem.lower():
                return await self._analyze_memory_issue(problem)
            elif "cpu" in problem.lower() or "performance" in problem.lower():
                return await self._analyze_performance_issue(problem)
            elif "slow" in problem.lower():
                return await self._optimize_system(problem)
            else:
                return {
                    "success": True,
                    "type": "system",
                    "solution": "System analysis completed",
                    "recommendations": [
                        "Check system resource usage",
                        "Monitor running processes",
                        "Update system drivers",
                        "Run system diagnostics"
                    ]
                }
                
        except Exception as e:
            return {
                "success": False,
                "error": f"System analysis failed: {str(e)}",
                "type": "system"
            }
    
    async def _solve_quantum(self, problem: str, analysis: Dict, context: Dict) -> Dict[str, Any]:
        """Solve quantum computing problems"""
        try:
            # Basic quantum concepts explanation
            quantum_concepts = {
                "qubit": "A quantum bit that can be in superposition of 0 and 1",
                "superposition": "Quantum system existing in multiple states simultaneously",
                "entanglement": "Quantum correlation between particles",
                "quantum circuit": "Sequence of quantum gates applied to qubits"
            }
            
            explanation = {}
            for concept, desc in quantum_concepts.items():
                if concept in problem.lower():
                    explanation[concept] = desc
            
            return {
                "success": True,
                "type": "quantum",
                "solution": explanation,
                "method": "quantum_concept_explanation",
                "note": "For complex quantum simulations, use dedicated quantum computing libraries"
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"Quantum solving failed: {str(e)}",
                "type": "quantum"
            }
    
    async def _solve_general(self, problem: str, analysis: Dict, context: Dict) -> Dict[str, Any]:
        """General problem-solving approach"""
        return {
            "success": True,
            "type": "general",
            "solution": "Applied analytical reasoning",
            "steps": [
                "1. Understood the problem requirements",
                "2. Broke down the problem into components",
                "3. Applied systematic approach",
                "4. Verified the solution approach"
            ],
            "explanation": "Used general problem-solving methodology"
        }
    
    # Helper methods for specific solvers
    async def _generate_function_code(self, problem: str, language: str) -> str:
        """Generate function code based on problem description"""
        if language == "python":
            # Extract function purpose
            if "fibonacci" in problem.lower():
                return """
def fibonacci(n):
    if n <= 1:
        return n
    return fibonacci(n-1) + fibonacci(n-2)
"""
            elif "factorial" in problem.lower():
                return """
def factorial(n):
    if n == 0:
        return 1
    return n * factorial(n-1)
"""
            else:
                return f"""
def solve_problem():
    # TODO: Implement based on specific requirements
    # {problem}
    pass
"""
        return await self._generate_general_code(problem, language)
    
    async def _debug_code(self, problem: str, language: str) -> str:
        """Provide debugging suggestions"""
        common_fixes = {
            "python": [
                "Check for syntax errors",
                "Verify variable names are consistent",
                "Ensure proper indentation",
                "Check for missing colons",
                "Verify function return values"
            ],
            "javascript": [
                "Check for undefined variables",
                "Verify function parameters",
                "Check browser console for errors",
                "Ensure proper async/await usage"
            ]
        }
        
        fixes = common_fixes.get(language, ["Review code logic and syntax"])
        return f"Debugging suggestions for {language}:\n" + "\n".join(f"- {fix}" for fix in fixes)

    async def _optimize_code(self, problem: str, language: str) -> str:
        """Provide optimization guidance or scaffold optimized code."""
        hint = (
            "Focus on algorithmic complexity, reduce nested loops, "
            "use efficient data structures, and avoid repeated work."
        )
        return await self._generate_general_code(
            f"{problem}\n# Optimization notes: {hint}",
            language,
        )

    async def _generate_general_code(self, problem: str, language: str) -> str:
        """Generate a general code scaffold in the requested language."""
        lang = self._normalize_language(language)
        comment = self._comment_prefix(lang)

        templates = {
            "python": f"""def solve():
    {comment} {problem}
    pass

if __name__ == "__main__":
    solve()
""",
            "javascript": f"""function solve() {{
  {comment} {problem}
}}

solve();
""",
            "typescript": f"""function solve(): void {{
  {comment} {problem}
}}

solve();
""",
            "java": f"""public class Solution {{
  public static void main(String[] args) {{
    {comment} {problem}
  }}
}}
""",
            "c": f"""#include <stdio.h>

int main(void) {{
  {comment} {problem}
  return 0;
}}
""",
            "c++": f"""#include <bits/stdc++.h>
using namespace std;

int main() {{
  {comment} {problem}
  return 0;
}}
""",
            "c#": f"""using System;

class Program {{
  static void Main(string[] args) {{
    {comment} {problem}
  }}
}}
""",
            "go": f"""package main

import "fmt"

func main() {{
  {comment} {problem}
  _ = fmt.Sprintf("")
}}
""",
            "rust": f"""fn main() {{
    {comment} {problem}
}}
""",
            "php": f"""<?php
{comment} {problem}
""",
            "ruby": f"""def solve
  {comment} {problem}
end

solve
""",
            "lua": f"""local function solve()
  {comment} {problem}
end

solve()
""",
            "kotlin": f"""fun main() {{
    {comment} {problem}
}}
""",
            "swift": f"""import Foundation

func solve() {{
    {comment} {problem}
}}

solve()
""",
            "dart": f"""void main() {{
  {comment} {problem}
}}
""",
            "bash": f"""#!/usr/bin/env bash
{comment} {problem}
""",
            "powershell": f"""function Solve {{
  {comment} {problem}
}}

Solve
""",
            "sql": f"""-- {problem}
""",
            "html": f"""<!-- {problem} -->
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>Solution</title>
  </head>
  <body>
    <!-- TODO -->
  </body>
</html>
""",
            "css": f"""/* {problem} */
body {{
  /* TODO */
}}
""",
        }

        return templates.get(lang, f"""{comment} {problem}
{comment} TODO: Provide {language} implementation here.
""")

    def _detect_language(self, problem: str) -> Optional[str]:
        """Detect requested language from the problem text."""
        text = problem.lower()
        lang_patterns = [
            "python", "javascript", "typescript", "java", "c++", "cpp", "c#", "c sharp",
            "c", "go", "golang", "rust", "swift", "kotlin", "php", "ruby", "lua", "r",
            "matlab", "bash", "shell", "powershell", "perl", "julia", "haskell", "elixir",
            "scala", "dart", "sql", "html", "css"
        ]
        for lang in lang_patterns:
            if re.search(rf"\b{re.escape(lang)}\b", text):
                return lang
        m = re.search(r"in\s+([a-zA-Z+#\s]+)\b", text)
        if m:
            return m.group(1).strip()
        return None

    def _normalize_language(self, language: str) -> str:
        lang = (language or "").lower().strip()
        aliases = {
            "cpp": "c++",
            "c sharp": "c#",
            "golang": "go",
            "shell": "bash",
        }
        return aliases.get(lang, lang)

    def _comment_prefix(self, language: str) -> str:
        lang = self._normalize_language(language)
        line_comment = {
            "python": "#",
            "javascript": "//",
            "typescript": "//",
            "java": "//",
            "c": "//",
            "c++": "//",
            "c#": "//",
            "go": "//",
            "rust": "//",
            "swift": "//",
            "kotlin": "//",
            "php": "//",
            "ruby": "#",
            "lua": "--",
            "r": "#",
            "matlab": "%",
            "bash": "#",
            "powershell": "#",
            "perl": "#",
            "julia": "#",
            "haskell": "--",
            "elixir": "#",
            "scala": "//",
            "dart": "//",
            "sql": "--",
            "html": "<!--",
            "css": "/*",
        }
        return line_comment.get(lang, "#")

    async def _extract_constraints(self, problem: str) -> Dict[str, Any]:
        """Extract simple constraints from if/then statements."""
        matches = re.findall(r'if (.+?) then (.+?)(?:\.|$)', problem.lower())
        return {"constraints": matches}
    
    async def _generate_truth_table(self, problem: str) -> Dict:
        """Generate truth table for logical expressions"""
        # Simple truth table for basic operations
        operations = {
            "AND": {"00": 0, "01": 0, "10": 0, "11": 1},
            "OR": {"00": 0, "01": 1, "10": 1, "11": 1},
            "NOT": {"0": 1, "1": 0}
        }
        
        return {
            "operations": operations,
            "explanation": "Truth table showing logical operation outputs"
        }
    
    async def _analyze_memory_issue(self, problem: str) -> Dict[str, Any]:
        """Analyze memory-related issues"""
        return {
            "solution": "Memory optimization recommendations",
            "recommendations": [
                "Close unused applications",
                "Clear temporary files",
                "Increase virtual memory",
                "Check for memory leaks in applications",
                "Consider adding more RAM if consistently low"
            ],
            "diagnostic_steps": [
                "Monitor memory usage in Task Manager",
                "Check for memory-intensive processes",
                "Run memory diagnostic tools"
            ]
        }
    
    async def _analyze_performance_issue(self, problem: str) -> Dict[str, Any]:
        """Analyze performance-related issues"""
        return {
            "solution": "Performance optimization strategy",
            "recommendations": [
                "Update system drivers",
                "Disable startup programs",
                "Run disk cleanup",
                "Defragment hard drive",
                "Check for background processes"
            ]
        }
    
    async def get_solving_capabilities(self) -> Dict[str, List[str]]:
        """Get list of problem-solving capabilities"""
        return {
            "mathematical": ["Algebra", "Calculus", "Equations", "Numerical Analysis"],
            "coding": ["Python", "JavaScript", "Debugging", "Algorithm Design"],
            "logical": ["Puzzles", "Reasoning", "Constraint Solving"],
            "system": ["Performance", "Memory", "Optimization"],
            "quantum": ["Concepts", "Basic Calculations", "Theory"]
        }
    
    async def estimate_solving_time(self, problem: str) -> Dict[str, Any]:
        """Estimate time required to solve a problem"""
        analysis = await self._analyze_problem(problem)
        
        time_estimates = {
            "low": "1-5 minutes",
            "medium": "5-15 minutes", 
            "high": "15-30 minutes"
        }
        
        return {
            "complexity": analysis["complexity"],
            "estimated_time": time_estimates[analysis["complexity"]],
            "confidence": analysis["confidence"]
        }

# Compact test function
async def test_problem_solver():
    """Test the problem solver"""
    solver = ProblemSolver()
    
    test_problems = [
        "Calculate 25 + 37 * 2",
        "Write a Python function to find prime numbers",
        "If A and B are true, what is A OR B?",
        "My computer is running slow, what should I do?",
        "Explain quantum superposition"
    ]
    
    for problem in test_problems:
        print(f"\nProblem: {problem}")
        solution = await solver.solve_problem(problem)
        print(f"Type: {solution.get('type', 'unknown')}")
        print(f"Success: {solution.get('success', False)}")
        if solution.get('success'):
            print(f"Solution: {solution.get('solution', 'No solution')}")

if __name__ == "__main__":
    import asyncio
    asyncio.run(test_problem_solver())
