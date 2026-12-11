"""Base class for all pipeline stages (inheritance + polymorphism)."""
import time


class PipelineStage:
    """Parent class of every stage.

    Each child class (AcquireStage, ValidateStage, ...) OVERRIDES run().
    The runner only calls stage.execute(records), so it can treat every
    stage the same way. That is polymorphism.
    """

    name = "Stage"

    def __init__(self):
        self._errors = []          # _protected: child classes may use it
        self.__started_at = None   # __private: only this class touches it
        self.log = {}

    @property
    def errors(self):
        return list(self._errors)

    def add_error(self, message):
        self._errors.append(message)

    def run(self, records):
        """Do the stage's work. Every child class must override this."""
        raise NotImplementedError(f"{self.__class__.__name__} must override run()")

    def execute(self, records):
        """Run the stage and record what happened (the run log)."""
        self._errors = []
        self.__started_at = time.perf_counter()
        records_in = len(records) if records is not None else 0
        status = "done"
        try:
            output = self.run(records)
        except Exception as error:   # a stage crashed: mark it failed, then re-raise
            status = "failed"
            self.add_error(str(error))
            output = []
            raise
        finally:
            elapsed_ms = (time.perf_counter() - self.__started_at) * 1000
            self.log = {
                "stage": self.name,
                "status": status,
                "records_in": records_in,
                "records_out": len(output),
                "errors": len(self._errors),
                "error_messages": list(self._errors),
                "run_time_ms": round(elapsed_ms, 2),
            }
        return output
